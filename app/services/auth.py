"""
认证服务模块 - API Key 验证和 Provider 访问权限检查

Requirements:
- 3.2: WHEN Client_App 发送请求时, THE Gateway SHALL 验证请求中的 API_Key 有效性
- 3.3: IF API_Key 无效或已禁用, THEN THE Gateway SHALL 返回 401 未授权错误
- 3.4: THE Gateway SHALL 支持为每个 API_Key 设置允许访问的 Provider 列表
- 3.5: WHEN API_Key 尝试访问未授权的 Provider 时, THE Gateway SHALL 返回 403 禁止访问错误
"""

import json
from datetime import datetime
from typing import Optional

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import APIKey
from app.utils.crypto import hash_api_key, verify_api_key


class APIKeyInfo(BaseModel):
    """API Key 信息模型"""
    key_id: str
    name: str
    allowed_providers: list[str]
    quota_limits: dict
    is_active: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


class AuthenticationError(Exception):
    """认证错误 - API Key 无效或已禁用 (401)"""
    pass


class AuthorizationError(Exception):
    """授权错误 - 无权访问指定 Provider (403)"""
    pass


class AuthService:
    """
    认证服务
    
    负责 API Key 验证和 Provider 访问权限检查
    """
    
    def __init__(self, session: AsyncSession):
        """
        初始化认证服务
        
        Args:
            session: 数据库会话
        """
        self._session = session
    
    async def validate_api_key(self, api_key: str) -> Optional[APIKeyInfo]:
        """
        验证 API Key，返回关联信息
        
        Requirements: 3.2 - THE Gateway SHALL 验证请求中的 API_Key 有效性
        
        Args:
            api_key: 待验证的 API Key
            
        Returns:
            APIKeyInfo 如果验证成功，否则 None
        """
        if not api_key:
            return None
        
        # 计算 API Key 的哈希值
        key_hash = hash_api_key(api_key)
        
        # 查询数据库
        stmt = select(APIKey).where(APIKey.key_hash == key_hash)
        result = await self._session.execute(stmt)
        db_key = result.scalar_one_or_none()
        
        if db_key is None:
            return None
        
        # 检查是否启用
        if not db_key.is_active:
            return None
        
        # 解析允许的 Provider 列表
        allowed_providers = []
        if db_key.allowed_providers:
            try:
                allowed_providers = json.loads(db_key.allowed_providers)
            except json.JSONDecodeError:
                allowed_providers = []
        
        # 构建配额限制信息
        quota_limits = {
            "daily_call_limit": db_key.daily_call_limit,
            "monthly_call_limit": db_key.monthly_call_limit,
            "daily_token_limit": db_key.daily_token_limit,
            "monthly_token_limit": db_key.monthly_token_limit,
        }
        
        return APIKeyInfo(
            key_id=db_key.id,
            name=db_key.name,
            allowed_providers=allowed_providers,
            quota_limits=quota_limits,
            is_active=db_key.is_active,
            created_at=db_key.created_at,
        )
    
    async def authenticate(self, api_key: str) -> APIKeyInfo:
        """
        认证 API Key，失败时抛出异常
        
        Requirements: 3.3 - IF API_Key 无效或已禁用, THEN THE Gateway SHALL 返回 401 未授权错误
        
        Args:
            api_key: 待验证的 API Key
            
        Returns:
            APIKeyInfo 验证成功的 API Key 信息
            
        Raises:
            AuthenticationError: 如果 API Key 无效或已禁用
        """
        key_info = await self.validate_api_key(api_key)
        
        if key_info is None:
            raise AuthenticationError("Invalid or disabled API key")
        
        return key_info
    
    def check_provider_access(self, api_key_info: APIKeyInfo, provider: str) -> bool:
        """
        检查 API Key 是否有权访问指定 Provider
        
        Requirements: 3.4 - THE Gateway SHALL 支持为每个 API_Key 设置允许访问的 Provider 列表
        
        Args:
            api_key_info: API Key 信息
            provider: 目标 Provider 名称
            
        Returns:
            True 如果有权访问，否则 False
        """
        # 如果 allowed_providers 为空列表，表示允许访问所有 Provider
        if not api_key_info.allowed_providers:
            return True
        
        return provider.lower() in [p.lower() for p in api_key_info.allowed_providers]
    
    async def authorize_provider(self, api_key_info: APIKeyInfo, provider: str) -> None:
        """
        授权 Provider 访问，失败时抛出异常
        
        Requirements: 3.5 - WHEN API_Key 尝试访问未授权的 Provider 时, THE Gateway SHALL 返回 403 禁止访问错误
        
        Args:
            api_key_info: API Key 信息
            provider: 目标 Provider 名称
            
        Raises:
            AuthorizationError: 如果无权访问指定 Provider
        """
        if not self.check_provider_access(api_key_info, provider):
            raise AuthorizationError(
                f"API key '{api_key_info.name}' is not authorized to access provider '{provider}'"
            )
    
    async def authenticate_and_authorize(self, api_key: str, provider: str) -> APIKeyInfo:
        """
        完整的认证和授权流程
        
        Args:
            api_key: 待验证的 API Key
            provider: 目标 Provider 名称
            
        Returns:
            APIKeyInfo 验证成功的 API Key 信息
            
        Raises:
            AuthenticationError: 如果 API Key 无效或已禁用
            AuthorizationError: 如果无权访问指定 Provider
        """
        # 先认证
        key_info = await self.authenticate(api_key)
        
        # 再授权
        await self.authorize_provider(key_info, provider)
        
        return key_info


# 便捷函数

async def create_auth_service(session: AsyncSession) -> AuthService:
    """
    创建认证服务实例
    
    Args:
        session: 数据库会话
        
    Returns:
        AuthService 实例
    """
    return AuthService(session)
