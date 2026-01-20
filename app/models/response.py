"""
响应模型定义 - Pydantic 模型

Requirements:
- 1.5: THE Provider_Adapter SHALL 将 Provider 响应转换为统一的响应格式返回给 Client_App
- 8.2: THE Gateway SHALL 在错误响应中包含错误码、错误消息、请求 ID
"""

from typing import Any, Optional

from pydantic import BaseModel, Field


class UsageInfo(BaseModel):
    """Token 用量信息"""
    prompt_tokens: int = Field(default=0, description="输入 token 数")
    completion_tokens: int = Field(default=0, description="输出 token 数")
    total_tokens: int = Field(default=0, description="总 token 数")


class GenerateResponse(BaseModel):
    """
    统一响应格式
    
    Requirements: 1.5 - 将 Provider 响应转换为统一的响应格式
    """
    request_id: str = Field(..., description="请求追踪 ID")
    provider: str = Field(..., description="提供商名称")
    model: str = Field(..., description="模型名称")
    status: str = Field(
        ...,
        description="请求状态 (completed/pending/failed)"
    )
    content: Optional[str] = Field(default=None, description="生成的内容")
    task_id: Optional[str] = Field(
        default=None,
        description="异步任务 ID (async_mode=True 时返回)"
    )
    usage: Optional[UsageInfo] = Field(default=None, description="Token 用量信息")
    error: Optional[dict[str, Any]] = Field(default=None, description="错误信息")

    @classmethod
    def completed(
        cls,
        request_id: str,
        provider: str,
        model: str,
        content: str,
        usage: Optional[UsageInfo] = None,
    ) -> "GenerateResponse":
        """创建成功完成的响应"""
        return cls(
            request_id=request_id,
            provider=provider,
            model=model,
            status="completed",
            content=content,
            usage=usage,
        )

    @classmethod
    def pending(
        cls,
        request_id: str,
        provider: str,
        model: str,
        task_id: str,
    ) -> "GenerateResponse":
        """创建异步任务待处理的响应"""
        return cls(
            request_id=request_id,
            provider=provider,
            model=model,
            status="pending",
            task_id=task_id,
        )

    @classmethod
    def failed(
        cls,
        request_id: str,
        provider: str,
        model: str,
        error_code: str,
        error_message: str,
    ) -> "GenerateResponse":
        """创建失败的响应"""
        return cls(
            request_id=request_id,
            provider=provider,
            model=model,
            status="failed",
            error={"code": error_code, "message": error_message},
        )


class ErrorResponse(BaseModel):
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
    def from_error(
        cls,
        error_code: str,
        error_message: str,
        request_id: str,
        details: Optional[dict[str, Any]] = None,
    ) -> "ErrorResponse":
        """从错误信息创建错误响应"""
        return cls(
            error_code=error_code,
            error_message=error_message,
            request_id=request_id,
            details=details,
        )


class ChatCompletionChoice(BaseModel):
    """OpenAI 兼容的 Choice 格式"""
    index: int = Field(default=0, description="选项索引")
    message: dict[str, str] = Field(..., description="生成的消息")
    finish_reason: Optional[str] = Field(default="stop", description="结束原因")


class ChatCompletionResponse(BaseModel):
    """
    OpenAI 兼容的 Chat Completion 响应格式
    
    用于 POST /api/v1/chat/completions 接口
    """
    id: str = Field(..., description="响应 ID")
    object: str = Field(default="chat.completion", description="对象类型")
    created: int = Field(..., description="创建时间戳")
    model: str = Field(..., description="模型名称")
    choices: list[ChatCompletionChoice] = Field(..., description="生成的选项列表")
    usage: Optional[UsageInfo] = Field(default=None, description="Token 用量信息")

    @classmethod
    def from_generate_response(
        cls,
        response: GenerateResponse,
        created_timestamp: int,
    ) -> "ChatCompletionResponse":
        """从 GenerateResponse 转换为 OpenAI 兼容格式"""
        return cls(
            id=response.request_id,
            created=created_timestamp,
            model=response.model,
            choices=[
                ChatCompletionChoice(
                    index=0,
                    message={"role": "assistant", "content": response.content or ""},
                    finish_reason="stop",
                )
            ],
            usage=response.usage,
        )
