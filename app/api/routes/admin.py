"""
管理接口路由 - API Key 和 Provider 凭据管理

Requirements:
- 3.1: THE Gateway SHALL 支持创建、查看、禁用 API_Key
- 4.1: THE Gateway SHALL 支持安全存储各 Provider 的 Provider_Credential
- 4.2: THE Gateway SHALL 支持为同一 Provider 配置多个 Provider_Credential
- 4.4: THE Gateway SHALL 支持更新和删除 Provider_Credential
"""

import json
import secrets
import uuid
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.dependencies import SessionDep
from app.config import get_settings
from app.models.database import APIKey, ProviderCredential
from app.utils.crypto import encrypt_credentials, hash_api_key
from app.utils.errors import (
    ErrorCode,
    GatewayError,
    InternalError,
    InvalidRequestError,
    ResourceNotFoundError,
    get_status_code,
    safe_error_response,
)

router = APIRouter()


# ============================================================================
# 请求/响应模型
# ============================================================================

class CreateAPIKeyRequest(BaseModel):
    """创建 API Key 请求"""
    name: str = Field(..., description="API Key 名称/描述")
    allowed_providers: Optional[list[str]] = Field(
        default=None,
        description="允许访问的 Provider 列表，为空表示允许所有"
    )
    daily_call_limit: Optional[int] = Field(
        default=None,
        ge=0,
        description="每日调用次数限制"
    )
    monthly_call_limit: Optional[int] = Field(
        default=None,
        ge=0,
        description="每月调用次数限制"
    )
    daily_token_limit: Optional[int] = Field(
        default=None,
        ge=0,
        description="每日 token 限制"
    )
    monthly_token_limit: Optional[int] = Field(
        default=None,
        ge=0,
        description="每月 token 限制"
    )


class APIKeyResponse(BaseModel):
    """API Key 响应"""
    id: str
    name: str
    api_key: Optional[str] = Field(
        default=None,
        description="API Key 明文 (仅在创建时返回)"
    )
    allowed_providers: list[str]
    daily_call_limit: int
    monthly_call_limit: int
    daily_token_limit: int
    monthly_token_limit: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class UpdateAPIKeyRequest(BaseModel):
    """更新 API Key 请求"""
    name: Optional[str] = Field(default=None, description="API Key 名称/描述")
    allowed_providers: Optional[list[str]] = Field(
        default=None,
        description="允许访问的 Provider 列表"
    )
    daily_call_limit: Optional[int] = Field(default=None, ge=0)
    monthly_call_limit: Optional[int] = Field(default=None, ge=0)
    daily_token_limit: Optional[int] = Field(default=None, ge=0)
    monthly_token_limit: Optional[int] = Field(default=None, ge=0)
    is_active: Optional[bool] = Field(default=None, description="是否启用")


class CreateProviderCredentialRequest(BaseModel):
    """创建 Provider 凭据请求"""
    provider: str = Field(..., description="Provider 名称")
    name: str = Field(..., description="凭据名称/描述")
    credentials: dict[str, Any] = Field(..., description="凭据内容 (将被加密存储)")


class ProviderCredentialResponse(BaseModel):
    """Provider 凭据响应"""
    id: str
    provider: str
    name: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class UpdateProviderCredentialRequest(BaseModel):
    """更新 Provider 凭据请求"""
    name: Optional[str] = Field(default=None, description="凭据名称/描述")
    credentials: Optional[dict[str, Any]] = Field(
        default=None,
        description="凭据内容 (将被加密存储)"
    )
    is_active: Optional[bool] = Field(default=None, description="是否启用")


# ============================================================================
# API Key 管理路由
# ============================================================================

@router.post("/api-keys", response_model=APIKeyResponse, status_code=201)
async def create_api_key(
    request: CreateAPIKeyRequest,
    session: SessionDep,
) -> APIKeyResponse:
    """
    创建 API Key
    
    Requirements: 3.1 - THE Gateway SHALL 支持创建、查看、禁用 API_Key
    
    Args:
        request: 创建请求
        session: 数据库会话
    
    Returns:
        APIKeyResponse: 创建的 API Key 信息 (包含明文 API Key)
    """
    request_id = str(uuid.uuid4())
    
    try:
        settings = get_settings()
        
        # 生成 API Key (32 字节随机字符串)
        api_key = secrets.token_urlsafe(32)
        key_hash = hash_api_key(api_key)
        
        # 准备配额限制
        daily_call_limit = request.daily_call_limit or settings.default_daily_call_limit
        monthly_call_limit = request.monthly_call_limit or settings.default_monthly_call_limit
        daily_token_limit = request.daily_token_limit or settings.default_daily_token_limit
        monthly_token_limit = request.monthly_token_limit or settings.default_monthly_token_limit
        
        # 准备允许的 Provider 列表
        allowed_providers_json = None
        if request.allowed_providers:
            allowed_providers_json = json.dumps(request.allowed_providers)
        
        # 创建数据库记录
        db_key = APIKey(
            id=str(uuid.uuid4()),
            name=request.name,
            key_hash=key_hash,
            allowed_providers=allowed_providers_json,
            daily_call_limit=daily_call_limit,
            monthly_call_limit=monthly_call_limit,
            daily_token_limit=daily_token_limit,
            monthly_token_limit=monthly_token_limit,
            is_active=True,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        
        session.add(db_key)
        await session.commit()
        await session.refresh(db_key)
        
        return APIKeyResponse(
            id=db_key.id,
            name=db_key.name,
            api_key=api_key,  # 仅在创建时返回明文
            allowed_providers=request.allowed_providers or [],
            daily_call_limit=db_key.daily_call_limit,
            monthly_call_limit=db_key.monthly_call_limit,
            daily_token_limit=db_key.daily_token_limit,
            monthly_token_limit=db_key.monthly_token_limit,
            is_active=db_key.is_active,
            created_at=db_key.created_at,
            updated_at=db_key.updated_at,
        )
        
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


@router.get("/api-keys", response_model=list[APIKeyResponse])
async def list_api_keys(
    session: SessionDep,
    active_only: bool = False,
) -> list[APIKeyResponse]:
    """
    列出所有 API Keys
    
    Requirements: 3.1 - THE Gateway SHALL 支持创建、查看、禁用 API_Key
    
    Args:
        session: 数据库会话
        active_only: 是否只返回启用的 API Keys
    
    Returns:
        API Key 列表
    """
    request_id = str(uuid.uuid4())
    
    try:
        stmt = select(APIKey)
        if active_only:
            stmt = stmt.where(APIKey.is_active == True)
        stmt = stmt.order_by(APIKey.created_at.desc())
        
        result = await session.execute(stmt)
        api_keys = result.scalars().all()
        
        return [
            APIKeyResponse(
                id=key.id,
                name=key.name,
                api_key=None,  # 不返回明文
                allowed_providers=json.loads(key.allowed_providers) if key.allowed_providers else [],
                daily_call_limit=key.daily_call_limit,
                monthly_call_limit=key.monthly_call_limit,
                daily_token_limit=key.daily_token_limit,
                monthly_token_limit=key.monthly_token_limit,
                is_active=key.is_active,
                created_at=key.created_at,
                updated_at=key.updated_at,
            )
            for key in api_keys
        ]
        
    except Exception as e:
        error_response = safe_error_response(e, request_id)
        raise HTTPException(
            status_code=500,
            detail=error_response.model_dump(),
        )


@router.get("/api-keys/{key_id}", response_model=APIKeyResponse)
async def get_api_key(
    key_id: str = Path(..., description="API Key ID"),
    session: SessionDep = None,
) -> APIKeyResponse:
    """
    获取指定 API Key 信息
    
    Requirements: 3.1 - THE Gateway SHALL 支持创建、查看、禁用 API_Key
    
    Args:
        key_id: API Key ID
        session: 数据库会话
    
    Returns:
        API Key 信息
    """
    request_id = str(uuid.uuid4())
    
    try:
        stmt = select(APIKey).where(APIKey.id == key_id)
        result = await session.execute(stmt)
        api_key = result.scalar_one_or_none()
        
        if api_key is None:
            raise ResourceNotFoundError(
                resource_type="API Key",
                resource_id=key_id,
                request_id=request_id,
            )
        
        return APIKeyResponse(
            id=api_key.id,
            name=api_key.name,
            api_key=None,  # 不返回明文
            allowed_providers=json.loads(api_key.allowed_providers) if api_key.allowed_providers else [],
            daily_call_limit=api_key.daily_call_limit,
            monthly_call_limit=api_key.monthly_call_limit,
            daily_token_limit=api_key.daily_token_limit,
            monthly_token_limit=api_key.monthly_token_limit,
            is_active=api_key.is_active,
            created_at=api_key.created_at,
            updated_at=api_key.updated_at,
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


@router.put("/api-keys/{key_id}", response_model=APIKeyResponse)
async def update_api_key(
    request: UpdateAPIKeyRequest,
    key_id: str = Path(..., description="API Key ID"),
    session: SessionDep = None,
) -> APIKeyResponse:
    """
    更新 API Key
    
    Requirements: 3.1 - THE Gateway SHALL 支持创建、查看、禁用 API_Key
    
    Args:
        request: 更新请求
        key_id: API Key ID
        session: 数据库会话
    
    Returns:
        更新后的 API Key 信息
    """
    request_id = str(uuid.uuid4())
    
    try:
        stmt = select(APIKey).where(APIKey.id == key_id)
        result = await session.execute(stmt)
        api_key = result.scalar_one_or_none()
        
        if api_key is None:
            raise ResourceNotFoundError(
                resource_type="API Key",
                resource_id=key_id,
                request_id=request_id,
            )
        
        # 更新字段
        if request.name is not None:
            api_key.name = request.name
        if request.allowed_providers is not None:
            api_key.allowed_providers = json.dumps(request.allowed_providers)
        if request.daily_call_limit is not None:
            api_key.daily_call_limit = request.daily_call_limit
        if request.monthly_call_limit is not None:
            api_key.monthly_call_limit = request.monthly_call_limit
        if request.daily_token_limit is not None:
            api_key.daily_token_limit = request.daily_token_limit
        if request.monthly_token_limit is not None:
            api_key.monthly_token_limit = request.monthly_token_limit
        if request.is_active is not None:
            api_key.is_active = request.is_active
        
        api_key.updated_at = datetime.utcnow()
        
        await session.commit()
        await session.refresh(api_key)
        
        return APIKeyResponse(
            id=api_key.id,
            name=api_key.name,
            api_key=None,
            allowed_providers=json.loads(api_key.allowed_providers) if api_key.allowed_providers else [],
            daily_call_limit=api_key.daily_call_limit,
            monthly_call_limit=api_key.monthly_call_limit,
            daily_token_limit=api_key.daily_token_limit,
            monthly_token_limit=api_key.monthly_token_limit,
            is_active=api_key.is_active,
            created_at=api_key.created_at,
            updated_at=api_key.updated_at,
        )
        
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


@router.delete("/api-keys/{key_id}", status_code=204)
async def delete_api_key(
    key_id: str = Path(..., description="API Key ID"),
    session: SessionDep = None,
) -> None:
    """
    删除 API Key
    
    Requirements: 3.1 - THE Gateway SHALL 支持创建、查看、禁用 API_Key
    
    Args:
        key_id: API Key ID
        session: 数据库会话
    """
    request_id = str(uuid.uuid4())
    
    try:
        stmt = select(APIKey).where(APIKey.id == key_id)
        result = await session.execute(stmt)
        api_key = result.scalar_one_or_none()
        
        if api_key is None:
            raise ResourceNotFoundError(
                resource_type="API Key",
                resource_id=key_id,
                request_id=request_id,
            )
        
        await session.delete(api_key)
        await session.commit()
        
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


# ============================================================================
# Provider 凭据管理路由
# ============================================================================

@router.post("/providers", response_model=ProviderCredentialResponse, status_code=201)
async def create_provider_credential(
    request: CreateProviderCredentialRequest,
    session: SessionDep,
) -> ProviderCredentialResponse:
    """
    添加 Provider 凭据
    
    Requirements:
    - 4.1: THE Gateway SHALL 支持安全存储各 Provider 的 Provider_Credential
    - 4.2: THE Gateway SHALL 支持为同一 Provider 配置多个 Provider_Credential
    
    Args:
        request: 创建请求
        session: 数据库会话
    
    Returns:
        创建的 Provider 凭据信息
    """
    request_id = str(uuid.uuid4())
    
    try:
        # 加密凭据
        try:
            encrypted_credentials = encrypt_credentials(request.credentials)
        except Exception as e:
            raise InternalError(
                internal_message=f"Failed to encrypt credentials: {str(e)}"
            )
        
        # 创建数据库记录
        db_credential = ProviderCredential(
            id=str(uuid.uuid4()),
            provider=request.provider,
            name=request.name,
            credentials_encrypted=encrypted_credentials,
            is_active=True,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        
        session.add(db_credential)
        await session.commit()
        await session.refresh(db_credential)
        
        return ProviderCredentialResponse(
            id=db_credential.id,
            provider=db_credential.provider,
            name=db_credential.name,
            is_active=db_credential.is_active,
            created_at=db_credential.created_at,
            updated_at=db_credential.updated_at,
        )
        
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


@router.get("/providers", response_model=list[ProviderCredentialResponse])
async def list_provider_credentials(
    session: SessionDep,
    provider: Optional[str] = None,
    active_only: bool = False,
) -> list[ProviderCredentialResponse]:
    """
    列出 Provider 凭据
    
    Requirements: 4.1 - THE Gateway SHALL 支持安全存储各 Provider 的 Provider_Credential
    
    Args:
        session: 数据库会话
        provider: 可选，按 Provider 过滤
        active_only: 是否只返回启用的凭据
    
    Returns:
        Provider 凭据列表
    """
    request_id = str(uuid.uuid4())
    
    try:
        stmt = select(ProviderCredential)
        
        if provider:
            stmt = stmt.where(ProviderCredential.provider == provider)
        if active_only:
            stmt = stmt.where(ProviderCredential.is_active == True)
        
        stmt = stmt.order_by(ProviderCredential.created_at.desc())
        
        result = await session.execute(stmt)
        credentials = result.scalars().all()
        
        return [
            ProviderCredentialResponse(
                id=cred.id,
                provider=cred.provider,
                name=cred.name,
                is_active=cred.is_active,
                created_at=cred.created_at,
                updated_at=cred.updated_at,
            )
            for cred in credentials
        ]
        
    except Exception as e:
        error_response = safe_error_response(e, request_id)
        raise HTTPException(
            status_code=500,
            detail=error_response.model_dump(),
        )


@router.get("/providers/{credential_id}", response_model=ProviderCredentialResponse)
async def get_provider_credential(
    credential_id: str = Path(..., description="Provider 凭据 ID"),
    session: SessionDep = None,
) -> ProviderCredentialResponse:
    """
    获取指定 Provider 凭据信息
    
    Requirements: 4.1 - THE Gateway SHALL 支持安全存储各 Provider 的 Provider_Credential
    
    Args:
        credential_id: Provider 凭据 ID
        session: 数据库会话
    
    Returns:
        Provider 凭据信息
    """
    request_id = str(uuid.uuid4())
    
    try:
        stmt = select(ProviderCredential).where(ProviderCredential.id == credential_id)
        result = await session.execute(stmt)
        credential = result.scalar_one_or_none()
        
        if credential is None:
            raise ResourceNotFoundError(
                resource_type="Provider Credential",
                resource_id=credential_id,
                request_id=request_id,
            )
        
        return ProviderCredentialResponse(
            id=credential.id,
            provider=credential.provider,
            name=credential.name,
            is_active=credential.is_active,
            created_at=credential.created_at,
            updated_at=credential.updated_at,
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


@router.put("/providers/{credential_id}", response_model=ProviderCredentialResponse)
async def update_provider_credential(
    request: UpdateProviderCredentialRequest,
    credential_id: str = Path(..., description="Provider 凭据 ID"),
    session: SessionDep = None,
) -> ProviderCredentialResponse:
    """
    更新 Provider 凭据
    
    Requirements: 4.4 - THE Gateway SHALL 支持更新和删除 Provider_Credential
    
    Args:
        request: 更新请求
        credential_id: Provider 凭据 ID
        session: 数据库会话
    
    Returns:
        更新后的 Provider 凭据信息
    """
    request_id = str(uuid.uuid4())
    
    try:
        stmt = select(ProviderCredential).where(ProviderCredential.id == credential_id)
        result = await session.execute(stmt)
        credential = result.scalar_one_or_none()
        
        if credential is None:
            raise ResourceNotFoundError(
                resource_type="Provider Credential",
                resource_id=credential_id,
                request_id=request_id,
            )
        
        # 更新字段
        if request.name is not None:
            credential.name = request.name
        if request.credentials is not None:
            try:
                credential.credentials_encrypted = encrypt_credentials(request.credentials)
            except Exception as e:
                raise InternalError(
                    internal_message=f"Failed to encrypt credentials: {str(e)}"
                )
        if request.is_active is not None:
            credential.is_active = request.is_active
        
        credential.updated_at = datetime.utcnow()
        
        await session.commit()
        await session.refresh(credential)
        
        return ProviderCredentialResponse(
            id=credential.id,
            provider=credential.provider,
            name=credential.name,
            is_active=credential.is_active,
            created_at=credential.created_at,
            updated_at=credential.updated_at,
        )
        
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


@router.delete("/providers/{credential_id}", status_code=204)
async def delete_provider_credential(
    credential_id: str = Path(..., description="Provider 凭据 ID"),
    session: SessionDep = None,
) -> None:
    """
    删除 Provider 凭据
    
    Requirements: 4.4 - THE Gateway SHALL 支持更新和删除 Provider_Credential
    
    Args:
        credential_id: Provider 凭据 ID
        session: 数据库会话
    """
    request_id = str(uuid.uuid4())
    
    try:
        stmt = select(ProviderCredential).where(ProviderCredential.id == credential_id)
        result = await session.execute(stmt)
        credential = result.scalar_one_or_none()
        
        if credential is None:
            raise ResourceNotFoundError(
                resource_type="Provider Credential",
                resource_id=credential_id,
                request_id=request_id,
            )
        
        await session.delete(credential)
        await session.commit()
        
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
