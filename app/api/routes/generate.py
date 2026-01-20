"""
生成接口路由 - 统一 API 接口和 OpenAI 兼容接口

Requirements:
- 1.1: THE Gateway SHALL 提供统一的 REST API 接口用于文本生成请求
- 1.2: WHEN Client_App 发送请求时, THE Gateway SHALL 接受包含 provider、model、prompt 等参数的标准请求格式
- 1.3: WHEN 请求指定特定 Provider 时, THE Request_Router SHALL 将请求路由到对应的 Provider_Adapter
"""

import time
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Path
from sqlalchemy import select

from app.adapters.base import ProviderAdapter
from app.api.dependencies import APIKeyDep, SessionDep
from app.config import get_settings
from app.models.database import ProviderCredential
from app.models.request import ChatCompletionRequest, GenerateRequest
from app.models.response import ChatCompletionResponse, GenerateResponse
from app.services.auth import AuthService, AuthorizationError
from app.services.quota import QuotaManager, QuotaExceededError
from app.services.router import RequestRouter, ProviderNotFoundError, NoProviderSpecifiedError
from app.services.usage import UsageTracker, UsageRecordCreate
from app.utils.crypto import decrypt_credentials
from app.utils.errors import (
    ErrorCode,
    GatewayError,
    InternalError,
    InvalidRequestError,
    ProviderNotFoundError as ProviderNotFoundGatewayError,
    ProviderUnavailableError,
    QuotaExceededError as QuotaExceededGatewayError,
    ResourceNotFoundError,
    TaskNotFoundError,
    get_status_code,
    safe_error_response,
)

router = APIRouter()


# ============================================================================
# 辅助函数
# ============================================================================

def get_adapters() -> dict[str, ProviderAdapter]:
    """
    获取所有已注册的 Provider 适配器
    
    Returns:
        Provider 名称到适配器实例的映射
    """
    from app.adapters.onerouter import OneRouterAdapter
    from app.adapters.wavespeed import WavespeedAdapter
    from app.adapters.liblib import LibLibAdapter
    
    return {
        "onerouter": OneRouterAdapter(),
        "wavespeed": WavespeedAdapter(),
        "liblib": LibLibAdapter(),
    }


async def get_provider_credential(
    session: SessionDep,
    provider: str,
) -> dict[str, Any]:
    """
    获取 Provider 凭据
    
    Args:
        session: 数据库会话
        provider: Provider 名称
    
    Returns:
        解密后的凭据字典
    
    Raises:
        ProviderUnavailableError: 如果没有可用的凭据
    """
    stmt = select(ProviderCredential).where(
        ProviderCredential.provider == provider,
        ProviderCredential.is_active == True,
    ).limit(1)
    
    result = await session.execute(stmt)
    credential_record = result.scalar_one_or_none()
    
    if credential_record is None:
        raise ProviderUnavailableError(
            provider=provider,
            reason=f"No active credentials found for provider '{provider}'",
        )
    
    # 解密凭据
    try:
        credentials = decrypt_credentials(credential_record.credentials_encrypted)
        return credentials
    except Exception as e:
        raise InternalError(
            internal_message=f"Failed to decrypt credentials for provider '{provider}': {str(e)}"
        )


async def record_usage_from_response(
    usage_tracker: UsageTracker,
    api_key_id: str,
    request_id: str,
    provider: str,
    model: str,
    response: GenerateResponse,
    response_time_ms: int,
) -> None:
    """
    从响应中记录用量
    
    Args:
        usage_tracker: 用量追踪器
        api_key_id: API Key ID
        request_id: 请求 ID
        provider: Provider 名称
        model: 模型名称
        response: 生成响应
        response_time_ms: 响应时间 (毫秒)
    """
    usage_record = UsageRecordCreate(
        api_key_id=api_key_id,
        provider=provider,
        model=model,
        request_id=request_id,
        prompt_tokens=response.usage.prompt_tokens if response.usage else 0,
        completion_tokens=response.usage.completion_tokens if response.usage else 0,
        total_tokens=response.usage.total_tokens if response.usage else 0,
        response_time_ms=response_time_ms,
        status=response.status,
        error_message=response.error.get("message") if response.error else None,
    )
    
    await usage_tracker.record_usage(usage_record)


# ============================================================================
# 路由处理函数
# ============================================================================

@router.post("/generate", response_model=GenerateResponse)
async def generate(
    request: GenerateRequest,
    api_key_info: APIKeyDep,
    session: SessionDep,
) -> GenerateResponse:
    """
    统一生成接口
    
    Requirements:
    - 1.1: THE Gateway SHALL 提供统一的 REST API 接口用于文本生成请求
    - 1.2: 接受包含 provider、model、prompt 等参数的标准请求格式
    - 1.3: 将请求路由到对应的 Provider_Adapter
    
    Args:
        request: 生成请求
        api_key_info: 已认证的 API Key 信息
        session: 数据库会话
    
    Returns:
        GenerateResponse: 生成响应
    """
    request_id = str(uuid.uuid4())
    start_time = time.time()
    
    try:
        # 初始化服务
        settings = get_settings()
        adapters = get_adapters()
        router_service = RequestRouter(adapters, settings)
        auth_service = AuthService(session)
        quota_manager = QuotaManager(session)
        usage_tracker = UsageTracker(session)
        
        # 路由到 Provider
        try:
            adapter = router_service.route(request)
            provider = adapter.provider_name
        except ProviderNotFoundError as e:
            raise ProviderNotFoundGatewayError(
                provider=e.provider,
                available_providers=e.available_providers,
                request_id=request_id,
            )
        except NoProviderSpecifiedError:
            raise InvalidRequestError(
                message="No provider specified and no default provider configured",
                request_id=request_id,
            )
        
        # 检查授权
        try:
            await auth_service.authorize_provider(api_key_info, provider)
        except AuthorizationError as e:
            raise HTTPException(
                status_code=get_status_code(ErrorCode.FORBIDDEN_PROVIDER),
                detail={
                    "error_code": ErrorCode.FORBIDDEN_PROVIDER,
                    "error_message": str(e),
                    "request_id": request_id,
                }
            )
        
        # 检查配额
        try:
            await quota_manager.consume_quota(api_key_info.key_id, calls=1, tokens=0)
        except QuotaExceededError as e:
            raise QuotaExceededGatewayError(
                quota_type=e.quota_type,
                limit=0,
                used=0,
                request_id=request_id,
            )
        
        # 获取 Provider 凭据
        credentials = await get_provider_credential(session, provider)
        
        # 调用 Provider 适配器
        response = await adapter.generate(request, credentials)
        response.request_id = request_id
        
        # 记录用量
        response_time_ms = int((time.time() - start_time) * 1000)
        await record_usage_from_response(
            usage_tracker,
            api_key_info.key_id,
            request_id,
            provider,
            request.model,
            response,
            response_time_ms,
        )
        
        await session.commit()
        return response
        
    except GatewayError as e:
        await session.rollback()
        raise HTTPException(
            status_code=e.status_code,
            detail=e.to_dict(),
        )
    except Exception as e:
        await session.rollback()
        error_response = safe_error_response(e, request_id)
        raise HTTPException(
            status_code=500,
            detail=error_response.model_dump(),
        )


@router.post("/chat/completions", response_model=ChatCompletionResponse)
async def chat_completions(
    request: ChatCompletionRequest,
    api_key_info: APIKeyDep,
    session: SessionDep,
) -> ChatCompletionResponse:
    """
    OpenAI 兼容的 Chat Completions 接口
    
    Requirements:
    - 1.1: THE Gateway SHALL 提供统一的 REST API 接口用于文本生成请求
    
    Args:
        request: Chat Completion 请求
        api_key_info: 已认证的 API Key 信息
        session: 数据库会话
    
    Returns:
        ChatCompletionResponse: OpenAI 兼容的响应
    """
    # 转换为统一格式
    generate_request = request.to_generate_request()
    
    # 调用统一生成接口
    response = await generate(generate_request, api_key_info, session)
    
    # 转换为 OpenAI 格式
    created_timestamp = int(time.time())
    return ChatCompletionResponse.from_generate_response(response, created_timestamp)


@router.get("/tasks/{task_id}", response_model=GenerateResponse)
async def get_task_status(
    task_id: str = Path(..., description="异步任务 ID"),
    api_key_info: APIKeyDep = None,
    session: SessionDep = None,
) -> GenerateResponse:
    """
    查询异步任务状态
    
    Requirements:
    - 1.1: THE Gateway SHALL 提供统一的 REST API 接口用于文本生成请求
    
    Args:
        task_id: 异步任务 ID
        api_key_info: 已认证的 API Key 信息
        session: 数据库会话
    
    Returns:
        GenerateResponse: 任务状态响应
    """
    request_id = str(uuid.uuid4())
    
    try:
        # 从用量记录中查找任务信息
        usage_tracker = UsageTracker(session)
        usage_record = await usage_tracker.get_record_by_request_id(task_id)
        
        if usage_record is None:
            raise TaskNotFoundError(task_id=task_id, request_id=request_id)
        
        # 检查 API Key 是否有权访问此任务
        if usage_record.api_key_id != api_key_info.key_id:
            raise ResourceNotFoundError(
                resource_type="Task",
                resource_id=task_id,
                request_id=request_id,
            )
        
        # 获取 Provider 适配器
        adapters = get_adapters()
        if usage_record.provider not in adapters:
            raise ProviderNotFoundGatewayError(
                provider=usage_record.provider,
                available_providers=list(adapters.keys()),
                request_id=request_id,
            )
        
        adapter = adapters[usage_record.provider]
        
        # 获取 Provider 凭据
        credentials = await get_provider_credential(session, usage_record.provider)
        
        # 查询任务状态
        response = await adapter.get_task_status(task_id, credentials)
        response.request_id = request_id
        
        # 如果任务完成，更新用量记录
        if response.status == "completed" and usage_record.status != "completed":
            updated_record = UsageRecordCreate(
                api_key_id=usage_record.api_key_id,
                provider=usage_record.provider,
                model=usage_record.model,
                request_id=task_id,
                prompt_tokens=response.usage.prompt_tokens if response.usage else 0,
                completion_tokens=response.usage.completion_tokens if response.usage else 0,
                total_tokens=response.usage.total_tokens if response.usage else 0,
                response_time_ms=usage_record.response_time_ms,
                status="completed",
            )
            await usage_tracker.record_usage(updated_record)
            await session.commit()
        
        return response
        
    except GatewayError as e:
        raise HTTPException(
            status_code=e.status_code,
            detail=e.to_dict(),
        )
    except Exception as e:
        error_response = safe_error_response(e, request_id)
        raise HTTPException(
            status_code=500,
            detail=error_response.model_dump(),
        )
