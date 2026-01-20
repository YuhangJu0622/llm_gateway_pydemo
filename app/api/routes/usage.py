"""
用量统计接口路由 - 用量统计和配额查询

Requirements:
- 5.2: THE Gateway SHALL 提供 API 查询指定 API_Key 的用量统计
- 5.3: THE Gateway SHALL 提供 API 查询指定 Provider 的用量统计
- 5.4: THE Gateway SHALL 支持按时间范围查询用量统计
- 6.4: THE Gateway SHALL 提供 API 查询 API_Key 的当前配额使用情况
"""

import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.dependencies import APIKeyDep, SessionDep
from app.services.quota import QuotaManager, QuotaStatus
from app.services.usage import UsageStats, UsageTracker, UsageRecordInfo
from app.utils.errors import (
    GatewayError,
    safe_error_response,
)

router = APIRouter()


# ============================================================================
# 响应模型
# ============================================================================

class UsageStatsResponse(BaseModel):
    """用量统计响应"""
    total_calls: int = Field(..., description="总调用次数")
    successful_calls: int = Field(..., description="成功调用次数")
    failed_calls: int = Field(..., description="失败调用次数")
    total_prompt_tokens: int = Field(..., description="总输入 token 数")
    total_completion_tokens: int = Field(..., description="总输出 token 数")
    total_tokens: int = Field(..., description="总 token 数")
    avg_response_time_ms: Optional[float] = Field(
        default=None,
        description="平均响应时间 (毫秒)"
    )


class UsageRecordResponse(BaseModel):
    """用量记录响应"""
    id: str
    api_key_id: str
    provider: str
    model: str
    request_id: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    response_time_ms: Optional[int]
    status: str
    error_message: Optional[str]
    created_at: datetime


class QuotaStatusResponse(BaseModel):
    """配额状态响应"""
    api_key_id: str
    daily_calls_used: int
    daily_calls_limit: int
    daily_calls_remaining: int
    monthly_calls_used: int
    monthly_calls_limit: int
    monthly_calls_remaining: int
    daily_tokens_used: int
    daily_tokens_limit: int
    daily_tokens_remaining: int
    monthly_tokens_used: int
    monthly_tokens_limit: int
    monthly_tokens_remaining: int


# ============================================================================
# 用量统计路由
# ============================================================================

@router.get("/stats", response_model=UsageStatsResponse)
async def get_usage_stats(
    api_key_info: APIKeyDep,
    session: SessionDep,
    provider: Optional[str] = Query(default=None, description="按 Provider 过滤"),
    start_time: Optional[datetime] = Query(default=None, description="开始时间"),
    end_time: Optional[datetime] = Query(default=None, description="结束时间"),
) -> UsageStatsResponse:
    """
    查询用量统计
    
    Requirements:
    - 5.2: THE Gateway SHALL 提供 API 查询指定 API_Key 的用量统计
    - 5.3: THE Gateway SHALL 提供 API 查询指定 Provider 的用量统计
    - 5.4: THE Gateway SHALL 支持按时间范围查询用量统计
    
    Args:
        api_key_info: 已认证的 API Key 信息
        session: 数据库会话
        provider: 可选，按 Provider 过滤
        start_time: 可选，开始时间
        end_time: 可选，结束时间
    
    Returns:
        用量统计信息
    """
    request_id = str(uuid.uuid4())
    
    try:
        usage_tracker = UsageTracker(session)
        
        # 查询用量统计 (自动按当前 API Key 过滤)
        stats = await usage_tracker.get_usage_stats(
            api_key_id=api_key_info.key_id,
            provider=provider,
            start_time=start_time,
            end_time=end_time,
        )
        
        return UsageStatsResponse(
            total_calls=stats.total_calls,
            successful_calls=stats.successful_calls,
            failed_calls=stats.failed_calls,
            total_prompt_tokens=stats.total_prompt_tokens,
            total_completion_tokens=stats.total_completion_tokens,
            total_tokens=stats.total_tokens,
            avg_response_time_ms=stats.avg_response_time_ms,
        )
        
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


@router.get("/records", response_model=list[UsageRecordResponse])
async def get_usage_records(
    api_key_info: APIKeyDep,
    session: SessionDep,
    provider: Optional[str] = Query(default=None, description="按 Provider 过滤"),
    start_time: Optional[datetime] = Query(default=None, description="开始时间"),
    end_time: Optional[datetime] = Query(default=None, description="结束时间"),
    limit: int = Query(default=100, ge=1, le=1000, description="返回记录数限制"),
    offset: int = Query(default=0, ge=0, description="偏移量"),
) -> list[UsageRecordResponse]:
    """
    查询用量记录列表
    
    Requirements:
    - 5.2: THE Gateway SHALL 提供 API 查询指定 API_Key 的用量统计
    - 5.3: THE Gateway SHALL 提供 API 查询指定 Provider 的用量统计
    - 5.4: THE Gateway SHALL 支持按时间范围查询用量统计
    
    Args:
        api_key_info: 已认证的 API Key 信息
        session: 数据库会话
        provider: 可选，按 Provider 过滤
        start_time: 可选，开始时间
        end_time: 可选，结束时间
        limit: 返回记录数限制
        offset: 偏移量
    
    Returns:
        用量记录列表
    """
    request_id = str(uuid.uuid4())
    
    try:
        usage_tracker = UsageTracker(session)
        
        # 查询用量记录 (自动按当前 API Key 过滤)
        records = await usage_tracker.get_usage_records(
            api_key_id=api_key_info.key_id,
            provider=provider,
            start_time=start_time,
            end_time=end_time,
            limit=limit,
            offset=offset,
        )
        
        return [
            UsageRecordResponse(
                id=record.id,
                api_key_id=record.api_key_id,
                provider=record.provider,
                model=record.model,
                request_id=record.request_id,
                prompt_tokens=record.prompt_tokens,
                completion_tokens=record.completion_tokens,
                total_tokens=record.total_tokens,
                response_time_ms=record.response_time_ms,
                status=record.status,
                error_message=record.error_message,
                created_at=record.created_at,
            )
            for record in records
        ]
        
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


# ============================================================================
# 配额查询路由
# ============================================================================

@router.get("/quota", response_model=QuotaStatusResponse)
async def get_quota_status(
    api_key_info: APIKeyDep,
    session: SessionDep,
) -> QuotaStatusResponse:
    """
    查询配额使用情况
    
    Requirements: 6.4 - THE Gateway SHALL 提供 API 查询 API_Key 的当前配额使用情况
    
    Args:
        api_key_info: 已认证的 API Key 信息
        session: 数据库会话
    
    Returns:
        配额状态信息
    """
    request_id = str(uuid.uuid4())
    
    try:
        quota_manager = QuotaManager(session)
        
        # 查询配额状态
        quota_status = await quota_manager.check_quota(api_key_info.key_id)
        
        return QuotaStatusResponse(
            api_key_id=quota_status.api_key_id,
            daily_calls_used=quota_status.daily_calls_used,
            daily_calls_limit=quota_status.daily_calls_limit,
            daily_calls_remaining=max(0, quota_status.daily_calls_limit - quota_status.daily_calls_used),
            monthly_calls_used=quota_status.monthly_calls_used,
            monthly_calls_limit=quota_status.monthly_calls_limit,
            monthly_calls_remaining=max(0, quota_status.monthly_calls_limit - quota_status.monthly_calls_used),
            daily_tokens_used=quota_status.daily_tokens_used,
            daily_tokens_limit=quota_status.daily_tokens_limit,
            daily_tokens_remaining=max(0, quota_status.daily_tokens_limit - quota_status.daily_tokens_used),
            monthly_tokens_used=quota_status.monthly_tokens_used,
            monthly_tokens_limit=quota_status.monthly_tokens_limit,
            monthly_tokens_remaining=max(0, quota_status.monthly_tokens_limit - quota_status.monthly_tokens_used),
        )
        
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
