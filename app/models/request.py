"""
请求模型定义 - Pydantic 模型

Requirements:
- 1.2: WHEN Client_App 发送请求时, THE Gateway SHALL 接受包含 provider、model、prompt 等参数的标准请求格式
"""

from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


class Message(BaseModel):
    """OpenAI 兼容的消息格式"""
    role: str = Field(..., description="消息角色 (system/user/assistant)")
    content: str = Field(..., description="消息内容")


class GenerateRequest(BaseModel):
    """
    统一请求格式
    
    Requirements: 1.2 - 接受包含 provider、model、prompt 等参数的标准请求格式
    """
    provider: Optional[str] = Field(
        default=None,
        description="目标提供商 (onerouter/wavespeed/liblib)，为空时使用默认配置"
    )
    model: str = Field(..., description="模型名称")
    prompt: Optional[str] = Field(default=None, description="文本提示 (与 messages 二选一)")
    messages: Optional[list[Message]] = Field(
        default=None,
        description="对话消息列表 (OpenAI 格式，与 prompt 二选一)"
    )
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        description="模型参数 (temperature, max_tokens 等)"
    )
    async_mode: bool = Field(
        default=False,
        description="是否使用异步模式 (返回 task_id 后续查询结果)"
    )

    @model_validator(mode='after')
    def validate_prompt_or_messages(self):
        if not self.prompt and not self.messages:
            raise ValueError("Either 'prompt' or 'messages' must be provided")
        if self.prompt and self.messages:
            raise ValueError("Cannot provide both 'prompt' and 'messages'")
        return self


class ChatCompletionRequest(BaseModel):
    """
    OpenAI 兼容的 Chat Completion 请求格式
    
    用于 POST /api/v1/chat/completions 接口
    """
    model: str = Field(..., description="模型名称")
    messages: list[Message] = Field(..., description="对话消息列表")
    temperature: Optional[float] = Field(default=None, ge=0, le=2, description="采样温度")
    max_tokens: Optional[int] = Field(default=None, gt=0, description="最大生成 token 数")
    top_p: Optional[float] = Field(default=None, ge=0, le=1, description="核采样参数")
    stream: bool = Field(default=False, description="是否流式输出")
    
    # 扩展字段
    provider: Optional[str] = Field(default=None, description="目标提供商")

    def to_generate_request(self) -> GenerateRequest:
        """转换为统一的 GenerateRequest 格式"""
        parameters = {}
        if self.temperature is not None:
            parameters["temperature"] = self.temperature
        if self.max_tokens is not None:
            parameters["max_tokens"] = self.max_tokens
        if self.top_p is not None:
            parameters["top_p"] = self.top_p
        if self.stream:
            parameters["stream"] = self.stream
            
        return GenerateRequest(
            provider=self.provider,
            model=self.model,
            messages=self.messages,
            parameters=parameters,
            async_mode=False,
        )
