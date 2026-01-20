"""
FastAPI 应用入口 - LLM API Gateway

Requirements: 1.1 - THE Gateway SHALL 提供统一的 REST API 接口用于文本生成请求

此模块负责:
- 创建 FastAPI 应用实例
- 注册所有路由
- 配置中间件
- 注册异常处理器
- 初始化数据库和适配器
"""

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import admin, generate, usage
from app.config import get_settings
from app.models.database import close_db, init_db
from app.utils.crypto import init_encryptor
from app.utils.errors import (
    ErrorCode,
    GatewayError,
    GatewayErrorResponse,
    safe_error_response,
)

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


# ============================================================================
# 应用生命周期管理
# ============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """
    应用生命周期管理
    
    在应用启动时初始化数据库，在应用关闭时清理资源
    """
    settings = get_settings()
    
    # 启动时初始化
    logger.info("Initializing LLM API Gateway...")
    logger.info(f"Database URL: {settings.database_url}")
    
    # 初始化加密器
    try:
        if not settings.encryption_key:
            raise ValueError(
                "ENCRYPTION_KEY is not configured. "
                "Please set it in .env file. "
                "Generate one with: python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
            )
        init_encryptor(settings.encryption_key)
        logger.info("Encryptor initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize encryptor: {e}")
        raise
    
    # 初始化数据库
    try:
        await init_db(settings.database_url)
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
        raise
    
    logger.info("LLM API Gateway started successfully")
    
    yield
    
    # 关闭时清理
    logger.info("Shutting down LLM API Gateway...")
    await close_db()
    logger.info("LLM API Gateway shut down successfully")


# ============================================================================
# 创建 FastAPI 应用
# ============================================================================

def create_app() -> FastAPI:
    """
    创建并配置 FastAPI 应用实例
    
    Returns:
        配置好的 FastAPI 应用实例
    """
    settings = get_settings()
    
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="统一 LLM API Gateway - 支持 OneRouter、Wavespeed、LibLib",
        lifespan=lifespan,
        debug=settings.debug,
    )
    
    # 注册路由
    register_routes(app, settings)
    
    # 注册异常处理器
    register_exception_handlers(app)
    
    # 注册中间件
    register_middlewares(app)
    
    return app


# ============================================================================
# 路由注册
# ============================================================================

def register_routes(app: FastAPI, settings) -> None:
    """
    注册所有 API 路由
    
    Args:
        app: FastAPI 应用实例
        settings: 应用配置
    """
    api_prefix = settings.api_prefix
    
    # 生成接口路由
    app.include_router(
        generate.router,
        prefix=api_prefix,
        tags=["Generate"],
    )
    
    # 管理接口路由
    app.include_router(
        admin.router,
        prefix=f"{api_prefix}/admin",
        tags=["Admin"],
    )
    
    # 用量统计接口路由
    app.include_router(
        usage.router,
        prefix=f"{api_prefix}/usage",
        tags=["Usage"],
    )
    
    # 健康检查接口
    @app.get("/health", tags=["Health"])
    async def health_check():
        """健康检查接口"""
        return {
            "status": "healthy",
            "service": settings.app_name,
            "version": settings.app_version,
        }
    
    logger.info(f"Routes registered with prefix: {api_prefix}")


# ============================================================================
# 异常处理器
# ============================================================================

def register_exception_handlers(app: FastAPI) -> None:
    """
    注册全局异常处理器
    
    Args:
        app: FastAPI 应用实例
    """
    
    @app.exception_handler(GatewayError)
    async def gateway_error_handler(request: Request, exc: GatewayError):
        """
        处理 Gateway 自定义异常
        
        Requirements: 8.2 - THE Gateway SHALL 在错误响应中包含错误码、错误消息、请求 ID
        """
        logger.warning(
            f"Gateway error: {exc.error_code} - {exc.message} "
            f"(request_id: {exc.request_id})"
        )
        
        return JSONResponse(
            status_code=exc.status_code,
            content=exc.to_dict(),
        )
    
    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        """
        处理 HTTP 异常
        
        Requirements: 8.2 - THE Gateway SHALL 在错误响应中包含错误码、错误消息、请求 ID
        """
        # 如果 detail 已经是 Gateway 错误格式，直接返回
        if isinstance(exc.detail, dict) and "error_code" in exc.detail:
            return JSONResponse(
                status_code=exc.status_code,
                content=exc.detail,
            )
        
        # 否则转换为标准格式
        error_response = GatewayErrorResponse.create(
            error_code=ErrorCode.INTERNAL_ERROR,
            message=str(exc.detail) if exc.detail else "HTTP 错误",
        )
        
        return JSONResponse(
            status_code=exc.status_code,
            content=error_response.model_dump(exclude_none=True),
        )
    
    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request,
        exc: RequestValidationError
    ):
        """
        处理请求验证错误
        
        Requirements: 8.3 - IF 请求参数无效, THEN THE Gateway SHALL 返回 400 错误并说明具体的参数问题
        """
        # 提取验证错误详情
        errors = exc.errors()
        error_details = []
        
        for error in errors:
            field = ".".join(str(loc) for loc in error["loc"])
            error_details.append({
                "field": field,
                "message": error["msg"],
                "type": error["type"],
            })
        
        error_response = GatewayErrorResponse.create(
            error_code=ErrorCode.INVALID_REQUEST,
            message="请求参数验证失败",
            details={"validation_errors": error_details},
        )
        
        logger.warning(f"Validation error: {error_details}")
        
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=error_response.model_dump(exclude_none=True),
        )
    
    @app.exception_handler(Exception)
    async def general_exception_handler(request: Request, exc: Exception):
        """
        处理所有未捕获的异常
        
        Requirements: 8.5 - WHEN 发生内部错误时, THE Gateway SHALL 返回 500 错误但不暴露内部实现细节
        """
        logger.error(f"Unhandled exception: {type(exc).__name__}: {str(exc)}", exc_info=True)
        
        # 使用安全错误响应，不暴露内部细节
        error_response = safe_error_response(exc)
        
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=error_response.model_dump(exclude_none=True),
        )
    
    logger.info("Exception handlers registered")


# ============================================================================
# 中间件
# ============================================================================

def register_middlewares(app: FastAPI) -> None:
    """
    注册中间件
    
    Args:
        app: FastAPI 应用实例
    """
    
    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        """记录所有请求"""
        logger.info(f"{request.method} {request.url.path}")
        response = await call_next(request)
        logger.info(f"{request.method} {request.url.path} - {response.status_code}")
        return response
    
    logger.info("Middlewares registered")


# ============================================================================
# 应用实例
# ============================================================================

# 创建应用实例
app = create_app()


# ============================================================================
# 开发服务器入口
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    
    settings = get_settings()
    
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
        log_level="info",
    )
