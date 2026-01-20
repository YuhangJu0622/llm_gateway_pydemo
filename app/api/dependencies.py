"""
API 依赖注入模块 - 提供认证、数据库会话等依赖

Requirements:
- 3.2: WHEN Client_App 发送请求时, THE Gateway SHALL 验证请求中的 API_Key 有效性
"""

from typing import Annotated, AsyncGenerator

from fastapi import Depends, Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import get_db_session
from app.services.auth import APIKeyInfo, AuthService, AuthenticationError, AuthorizationError
from app.utils.errors import ErrorCode, get_status_code


# ============================================================================
# 数据库会话依赖
# ============================================================================

async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """
    获取数据库会话依赖
    
    Yields:
        AsyncSession: 异步数据库会话
    """
    async for session in get_db_session():
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


# ============================================================================
# 认证依赖
# ============================================================================

async def get_api_key_from_header(
    authorization: str = Header(..., description="Authorization header with Bearer token")
) -> str:
    """
    从 Authorization header 中提取 API Key
    
    Args:
        authorization: Authorization header 值
    
    Returns:
        API Key 字符串
    
    Raises:
        HTTPException: 如果 header 格式无效
    """
    if not authorization:
        raise HTTPException(
            status_code=get_status_code(ErrorCode.INVALID_API_KEY),
            detail={
                "error_code": ErrorCode.INVALID_API_KEY,
                "error_message": "Missing Authorization header",
            }
        )
    
    # 支持 "Bearer <token>" 格式
    parts = authorization.split()
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1]
    
    # 也支持直接传递 API Key
    if len(parts) == 1:
        return parts[0]
    
    raise HTTPException(
        status_code=get_status_code(ErrorCode.INVALID_API_KEY),
        detail={
            "error_code": ErrorCode.INVALID_API_KEY,
            "error_message": "Invalid Authorization header format. Use 'Bearer <token>' or '<token>'",
        }
    )


async def authenticate_api_key(
    api_key: Annotated[str, Depends(get_api_key_from_header)],
    session: SessionDep,
) -> APIKeyInfo:
    """
    认证 API Key 依赖
    
    Requirements: 3.2 - THE Gateway SHALL 验证请求中的 API_Key 有效性
    
    Args:
        api_key: 从 header 提取的 API Key
        session: 数据库会话
    
    Returns:
        APIKeyInfo: 验证成功的 API Key 信息
    
    Raises:
        HTTPException: 如果认证失败
    """
    auth_service = AuthService(session)
    
    try:
        key_info = await auth_service.authenticate(api_key)
        return key_info
    except AuthenticationError as e:
        raise HTTPException(
            status_code=get_status_code(ErrorCode.INVALID_API_KEY),
            detail=e.to_dict(),
        )


APIKeyDep = Annotated[APIKeyInfo, Depends(authenticate_api_key)]


# ============================================================================
# 授权依赖工厂
# ============================================================================

def require_provider_access(provider: str):
    """
    创建 Provider 访问授权依赖
    
    Args:
        provider: 需要授权的 Provider 名称
    
    Returns:
        依赖函数
    """
    async def check_provider_access(
        api_key_info: APIKeyDep,
        session: SessionDep,
    ) -> APIKeyInfo:
        """
        检查 API Key 是否有权访问指定 Provider
        
        Args:
            api_key_info: 已认证的 API Key 信息
            session: 数据库会话
        
        Returns:
            APIKeyInfo: API Key 信息
        
        Raises:
            HTTPException: 如果无权访问
        """
        auth_service = AuthService(session)
        
        try:
            await auth_service.authorize_provider(api_key_info, provider)
            return api_key_info
        except AuthorizationError as e:
            raise HTTPException(
                status_code=get_status_code(ErrorCode.FORBIDDEN_PROVIDER),
                detail=e.to_dict(),
            )
    
    return check_provider_access


# ============================================================================
# 服务依赖
# ============================================================================

async def get_auth_service(session: SessionDep) -> AuthService:
    """
    获取认证服务依赖
    
    Args:
        session: 数据库会话
    
    Returns:
        AuthService 实例
    """
    return AuthService(session)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
