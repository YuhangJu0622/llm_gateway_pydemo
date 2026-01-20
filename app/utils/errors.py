"""
统一错误处理模块

Requirements:
- 8.1: WHEN Provider 返回错误时, THE Gateway SHALL 将错误转换为统一的错误响应格式
- 8.2: THE Gateway SHALL 在错误响应中包含错误码、错误消息、请求 ID
- 8.3: IF 请求参数无效, THEN THE Gateway SHALL 返回 400 错误并说明具体的参数问题
- 8.5: WHEN 发生内部错误时, THE Gateway SHALL 返回 500 错误但不暴露内部实现细节
"""

import uuid
from typing import Any, Optional

from pydantic import BaseModel, Field


# ============================================================================
# 错误码定义
# ============================================================================

class ErrorCode:
    """标准错误码常量"""
    
    # 认证错误 (401)
    INVALID_API_KEY = "INVALID_API_KEY"
    
    # 授权错误 (403)
    FORBIDDEN_PROVIDER = "FORBIDDEN_PROVIDER"
    
    # 请求错误 (400)
    INVALID_REQUEST = "INVALID_REQUEST"
    MISSING_PARAMETER = "MISSING_PARAMETER"
    INVALID_PARAMETER = "INVALID_PARAMETER"
    
    # 资源错误 (404)
    PROVIDER_NOT_FOUND = "PROVIDER_NOT_FOUND"
    TASK_NOT_FOUND = "TASK_NOT_FOUND"
    RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND"
    
    # 配额错误 (429)
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"
    
    # 上游错误 (502)
    PROVIDER_ERROR = "PROVIDER_ERROR"
    
    # 服务不可用 (503)
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    
    # 内部错误 (500)
    INTERNAL_ERROR = "INTERNAL_ERROR"


# 错误码到 HTTP 状态码和默认消息的映射
ERROR_DEFINITIONS: dict[str, tuple[int, str]] = {
    ErrorCode.INVALID_API_KEY: (401, "API Key 无效或已过期"),
    ErrorCode.FORBIDDEN_PROVIDER: (403, "无权访问该提供商"),
    ErrorCode.INVALID_REQUEST: (400, "请求参数无效"),
    ErrorCode.MISSING_PARAMETER: (400, "缺少必需参数"),
    ErrorCode.INVALID_PARAMETER: (400, "参数值无效"),
    ErrorCode.PROVIDER_NOT_FOUND: (404, "提供商不存在"),
    ErrorCode.TASK_NOT_FOUND: (404, "任务不存在"),
    ErrorCode.RESOURCE_NOT_FOUND: (404, "资源不存在"),
    ErrorCode.QUOTA_EXCEEDED: (429, "配额已用尽"),
    ErrorCode.RATE_LIMIT_EXCEEDED: (429, "请求频率超限"),
    ErrorCode.PROVIDER_ERROR: (502, "提供商返回错误"),
    ErrorCode.PROVIDER_UNAVAILABLE: (503, "提供商服务不可用"),
    ErrorCode.INTERNAL_ERROR: (500, "内部服务错误"),
}


def get_status_code(error_code: str) -> int:
    """获取错误码对应的 HTTP 状态码"""
    if error_code in ERROR_DEFINITIONS:
        return ERROR_DEFINITIONS[error_code][0]
    return 500


def get_default_message(error_code: str) -> str:
    """获取错误码对应的默认消息"""
    if error_code in ERROR_DEFINITIONS:
        return ERROR_DEFINITIONS[error_code][1]
    return "未知错误"


# ============================================================================
# 错误响应模型
# ============================================================================

class GatewayErrorResponse(BaseModel):
    """
    统一错误响应格式
    
    Requirements: 8.2 - THE Gateway SHALL 在错误响应中包含错误码、错误消息、请求 ID
    """
    error_code: str = Field(..., description="标准错误码")
    error_message: str = Field(..., description="用户友好的错误描述")
    request_id: str = Field(..., description="请求追踪 ID")
    details: Optional[dict[str, Any]] = Field(
        default=None,
        description="额外错误详情 (可选)"
    )

    @classmethod
    def create(
        cls,
        error_code: str,
        request_id: Optional[str] = None,
        message: Optional[str] = None,
        details: Optional[dict[str, Any]] = None,
    ) -> "GatewayErrorResponse":
        """
        创建错误响应
        
        Args:
            error_code: 错误码
            request_id: 请求 ID，为 None 时自动生成
            message: 自定义错误消息，为 None 时使用默认消息
            details: 额外错误详情
        """
        return cls(
            error_code=error_code,
            error_message=message or get_default_message(error_code),
            request_id=request_id or str(uuid.uuid4()),
            details=details,
        )


# ============================================================================
# 异常类定义
# ============================================================================

class GatewayError(Exception):
    """
    Gateway 基础异常类
    
    所有 Gateway 相关的异常都应继承此类
    """
    
    def __init__(
        self,
        error_code: str,
        message: Optional[str] = None,
        details: Optional[dict[str, Any]] = None,
        request_id: Optional[str] = None,
    ):
        self.error_code = error_code
        self.message = message or get_default_message(error_code)
        self.details = details
        self.request_id = request_id or str(uuid.uuid4())
        self.status_code = get_status_code(error_code)
        super().__init__(self.message)
    
    def to_response(self) -> GatewayErrorResponse:
        """转换为错误响应对象"""
        return GatewayErrorResponse(
            error_code=self.error_code,
            error_message=self.message,
            request_id=self.request_id,
            details=self.details,
        )
    
    def to_dict(self) -> dict[str, Any]:
        """转换为字典格式"""
        return self.to_response().model_dump(exclude_none=True)


class AuthenticationError(GatewayError):
    """认证错误 - API Key 无效或已禁用 (401)"""
    
    def __init__(
        self,
        message: Optional[str] = None,
        request_id: Optional[str] = None,
    ):
        super().__init__(
            error_code=ErrorCode.INVALID_API_KEY,
            message=message,
            request_id=request_id,
        )


class AuthorizationError(GatewayError):
    """授权错误 - 无权访问指定 Provider (403)"""
    
    def __init__(
        self,
        provider: str,
        message: Optional[str] = None,
        request_id: Optional[str] = None,
    ):
        details = {"provider": provider}
        super().__init__(
            error_code=ErrorCode.FORBIDDEN_PROVIDER,
            message=message or f"无权访问提供商: {provider}",
            details=details,
            request_id=request_id,
        )


class InvalidRequestError(GatewayError):
    """
    请求参数无效错误 (400)
    
    Requirements: 8.3 - IF 请求参数无效, THEN THE Gateway SHALL 返回 400 错误并说明具体的参数问题
    """
    
    def __init__(
        self,
        message: str,
        parameter: Optional[str] = None,
        request_id: Optional[str] = None,
    ):
        details = {}
        if parameter:
            details["parameter"] = parameter
        
        super().__init__(
            error_code=ErrorCode.INVALID_REQUEST,
            message=message,
            details=details if details else None,
            request_id=request_id,
        )


class MissingParameterError(GatewayError):
    """缺少必需参数错误 (400)"""
    
    def __init__(
        self,
        parameter: str,
        request_id: Optional[str] = None,
    ):
        super().__init__(
            error_code=ErrorCode.MISSING_PARAMETER,
            message=f"缺少必需参数: {parameter}",
            details={"parameter": parameter},
            request_id=request_id,
        )


class InvalidParameterError(GatewayError):
    """参数值无效错误 (400)"""
    
    def __init__(
        self,
        parameter: str,
        reason: str,
        request_id: Optional[str] = None,
    ):
        super().__init__(
            error_code=ErrorCode.INVALID_PARAMETER,
            message=f"参数 '{parameter}' 无效: {reason}",
            details={"parameter": parameter, "reason": reason},
            request_id=request_id,
        )


class ProviderNotFoundError(GatewayError):
    """Provider 不存在错误 (404)"""
    
    def __init__(
        self,
        provider: str,
        available_providers: Optional[list[str]] = None,
        request_id: Optional[str] = None,
    ):
        details: dict[str, Any] = {"provider": provider}
        if available_providers:
            details["available_providers"] = available_providers
        
        super().__init__(
            error_code=ErrorCode.PROVIDER_NOT_FOUND,
            message=f"提供商 '{provider}' 不存在",
            details=details,
            request_id=request_id,
        )


class TaskNotFoundError(GatewayError):
    """任务不存在错误 (404)"""
    
    def __init__(
        self,
        task_id: str,
        request_id: Optional[str] = None,
    ):
        super().__init__(
            error_code=ErrorCode.TASK_NOT_FOUND,
            message=f"任务 '{task_id}' 不存在",
            details={"task_id": task_id},
            request_id=request_id,
        )


class ResourceNotFoundError(GatewayError):
    """资源不存在错误 (404)"""
    
    def __init__(
        self,
        resource_type: str,
        resource_id: str,
        request_id: Optional[str] = None,
    ):
        super().__init__(
            error_code=ErrorCode.RESOURCE_NOT_FOUND,
            message=f"{resource_type} '{resource_id}' 不存在",
            details={"resource_type": resource_type, "resource_id": resource_id},
            request_id=request_id,
        )


class QuotaExceededError(GatewayError):
    """配额超限错误 (429)"""
    
    def __init__(
        self,
        quota_type: str,
        limit: int,
        used: int,
        request_id: Optional[str] = None,
    ):
        super().__init__(
            error_code=ErrorCode.QUOTA_EXCEEDED,
            message=f"{quota_type} 配额已用尽 (已用: {used}, 限制: {limit})",
            details={"quota_type": quota_type, "limit": limit, "used": used},
            request_id=request_id,
        )


class RateLimitExceededError(GatewayError):
    """请求频率超限错误 (429)"""
    
    def __init__(
        self,
        retry_after: Optional[int] = None,
        request_id: Optional[str] = None,
    ):
        details = {}
        if retry_after:
            details["retry_after_seconds"] = retry_after
        
        super().__init__(
            error_code=ErrorCode.RATE_LIMIT_EXCEEDED,
            message="请求频率超限，请稍后重试",
            details=details if details else None,
            request_id=request_id,
        )


class ProviderError(GatewayError):
    """
    Provider 返回错误 (502)
    
    Requirements: 8.1 - WHEN Provider 返回错误时, THE Gateway SHALL 将错误转换为统一的错误响应格式
    """
    
    def __init__(
        self,
        provider: str,
        original_error: Optional[str] = None,
        original_code: Optional[str] = None,
        request_id: Optional[str] = None,
    ):
        details: dict[str, Any] = {"provider": provider}
        if original_code:
            details["original_code"] = original_code
        if original_error:
            details["original_error"] = original_error
        
        super().__init__(
            error_code=ErrorCode.PROVIDER_ERROR,
            message=f"提供商 '{provider}' 返回错误",
            details=details,
            request_id=request_id,
        )


class ProviderUnavailableError(GatewayError):
    """Provider 服务不可用错误 (503)"""
    
    def __init__(
        self,
        provider: str,
        reason: Optional[str] = None,
        request_id: Optional[str] = None,
    ):
        details: dict[str, Any] = {"provider": provider}
        if reason:
            details["reason"] = reason
        
        super().__init__(
            error_code=ErrorCode.PROVIDER_UNAVAILABLE,
            message=f"提供商 '{provider}' 服务暂时不可用",
            details=details,
            request_id=request_id,
        )


class InternalError(GatewayError):
    """
    内部服务错误 (500)
    
    Requirements: 8.5 - WHEN 发生内部错误时, THE Gateway SHALL 返回 500 错误但不暴露内部实现细节
    
    注意: 此异常不会在响应中暴露内部错误详情
    """
    
    def __init__(
        self,
        internal_message: Optional[str] = None,
        request_id: Optional[str] = None,
    ):
        # 内部消息仅用于日志，不会暴露给客户端
        self._internal_message = internal_message
        
        super().__init__(
            error_code=ErrorCode.INTERNAL_ERROR,
            message="内部服务错误，请稍后重试",
            details=None,  # 不暴露内部细节
            request_id=request_id,
        )
    
    @property
    def internal_message(self) -> Optional[str]:
        """获取内部错误消息 (仅用于日志)"""
        return self._internal_message


# ============================================================================
# 错误转换工具函数
# ============================================================================

def convert_provider_error(
    provider: str,
    status_code: int,
    error_body: Optional[dict[str, Any]] = None,
    request_id: Optional[str] = None,
) -> GatewayError:
    """
    将 Provider 错误转换为 Gateway 错误
    
    Requirements: 8.1 - WHEN Provider 返回错误时, THE Gateway SHALL 将错误转换为统一的错误响应格式
    
    Args:
        provider: Provider 名称
        status_code: Provider 返回的 HTTP 状态码
        error_body: Provider 返回的错误响应体
        request_id: 请求 ID
    
    Returns:
        对应的 GatewayError 实例
    """
    # 提取原始错误信息
    original_error = None
    original_code = None
    
    if error_body:
        # 尝试从常见格式中提取错误信息
        original_error = (
            error_body.get("error", {}).get("message")
            or error_body.get("message")
            or error_body.get("error_message")
            or str(error_body)
        )
        original_code = (
            error_body.get("error", {}).get("code")
            or error_body.get("code")
            or error_body.get("error_code")
        )
    
    # 根据状态码判断错误类型
    if status_code == 503 or status_code == 504:
        return ProviderUnavailableError(
            provider=provider,
            reason=original_error,
            request_id=request_id,
        )
    
    # 其他错误统一作为 Provider 错误处理
    return ProviderError(
        provider=provider,
        original_error=original_error,
        original_code=original_code,
        request_id=request_id,
    )


def safe_error_response(
    error: Exception,
    request_id: Optional[str] = None,
) -> GatewayErrorResponse:
    """
    安全地将任意异常转换为错误响应
    
    Requirements: 8.5 - WHEN 发生内部错误时, THE Gateway SHALL 返回 500 错误但不暴露内部实现细节
    
    Args:
        error: 任意异常
        request_id: 请求 ID
    
    Returns:
        GatewayErrorResponse 实例
    """
    if isinstance(error, GatewayError):
        return error.to_response()
    
    # 对于非 Gateway 异常，返回通用内部错误
    # 不暴露原始异常信息
    return GatewayErrorResponse.create(
        error_code=ErrorCode.INTERNAL_ERROR,
        request_id=request_id,
        message="内部服务错误，请稍后重试",
    )


def get_error_status_code(error: Exception) -> int:
    """
    获取异常对应的 HTTP 状态码
    
    Args:
        error: 异常实例
    
    Returns:
        HTTP 状态码
    """
    if isinstance(error, GatewayError):
        return error.status_code
    return 500
