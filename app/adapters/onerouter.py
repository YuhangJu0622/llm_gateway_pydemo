"""
OneRouter 适配器 - OpenAI 兼容格式

Requirements:
- 2.1: THE Gateway SHALL 支持 OneRouter 提供商的 API 调用
- 1.4: THE Provider_Adapter SHALL 将统一请求格式转换为 Provider 特定的 API 格式
- 1.5: THE Provider_Adapter SHALL 将 Provider 响应转换为统一的响应格式返回给 Client_App
"""

import uuid
from typing import Any, Optional

import httpx

from app.adapters.base import ProviderAdapter
from app.models.request import GenerateRequest
from app.models.response import GenerateResponse, UsageInfo


class OneRouterAdapter(ProviderAdapter):
    """
    OneRouter 适配器 - OpenAI 兼容格式
    
    OneRouter 使用 OpenAI 兼容的 API 格式，支持 chat completions 接口。
    
    API 格式:
    - Endpoint: POST /v1/chat/completions
    - Auth: Bearer token in Authorization header
    - Request: OpenAI chat completions format
    - Response: OpenAI chat completions format
    
    Requirements:
    - 2.1: 支持 OneRouter 提供商的 API 调用
    - 1.4: 将统一请求格式转换为 OpenAI chat completions 格式
    - 1.5: 将 OpenAI 响应转换为统一的 GenerateResponse 格式
    """

    BASE_URL = "https://llm.onerouter.pro/v1"
    DEFAULT_TIMEOUT = 60.0

    @property
    def provider_name(self) -> str:
        """返回提供商名称"""
        return "onerouter"

    async def generate(
        self,
        request: GenerateRequest,
        credential: dict[str, Any],
    ) -> GenerateResponse:
        """
        执行生成请求
        
        将统一的 GenerateRequest 转换为 OpenAI chat completions 格式，
        调用 OneRouter API，并将响应转换为统一的 GenerateResponse。
        
        Args:
            request: 统一格式的生成请求
            credential: Provider 认证凭据，需包含 "api_key" 字段
        
        Returns:
            GenerateResponse: 统一格式的响应
        """
        request_id = str(uuid.uuid4())
        
        # 验证凭据
        api_key = credential.get("api_key")
        if not api_key:
            return GenerateResponse.failed(
                request_id=request_id,
                provider=self.provider_name,
                model=request.model,
                error_code="INVALID_CREDENTIAL",
                error_message="Missing 'api_key' in credential",
            )

        # 构建 OpenAI 格式的请求
        openai_request = self._build_openai_request(request)

        # 调用 API
        try:
            async with httpx.AsyncClient(timeout=self.DEFAULT_TIMEOUT) as client:
                response = await client.post(
                    f"{self.BASE_URL}/chat/completions",
                    json=openai_request,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                )

            # 处理响应
            if response.status_code == 200:
                return self._parse_success_response(
                    request_id=request_id,
                    model=request.model,
                    response_data=response.json(),
                )
            else:
                return self._parse_error_response(
                    request_id=request_id,
                    model=request.model,
                    status_code=response.status_code,
                    response_data=response.json() if response.content else {},
                )

        except httpx.TimeoutException:
            return GenerateResponse.failed(
                request_id=request_id,
                provider=self.provider_name,
                model=request.model,
                error_code="PROVIDER_TIMEOUT",
                error_message="Request to OneRouter timed out",
            )
        except httpx.RequestError as e:
            return GenerateResponse.failed(
                request_id=request_id,
                provider=self.provider_name,
                model=request.model,
                error_code="PROVIDER_UNAVAILABLE",
                error_message=f"Failed to connect to OneRouter: {str(e)}",
            )
        except Exception as e:
            return GenerateResponse.failed(
                request_id=request_id,
                provider=self.provider_name,
                model=request.model,
                error_code="INTERNAL_ERROR",
                error_message=f"Unexpected error: {str(e)}",
            )

    async def get_task_status(
        self,
        task_id: str,
        credential: dict[str, Any],
    ) -> GenerateResponse:
        """
        查询异步任务状态
        
        OneRouter 使用同步 API，不支持异步任务模式。
        此方法返回不支持的错误。
        
        Args:
            task_id: 异步任务 ID
            credential: Provider 认证凭据
        
        Returns:
            GenerateResponse: 错误响应，表示不支持异步任务
        """
        return GenerateResponse.failed(
            request_id=str(uuid.uuid4()),
            provider=self.provider_name,
            model="unknown",
            error_code="NOT_SUPPORTED",
            error_message="OneRouter does not support async task mode",
        )

    def validate_request(self, request: GenerateRequest) -> tuple[bool, Optional[str]]:
        """
        验证请求参数是否符合 OneRouter 要求
        
        Args:
            request: 待验证的生成请求
        
        Returns:
            tuple[bool, Optional[str]]: 验证结果
        """
        # 验证必须有 prompt 或 messages
        if not request.prompt and not request.messages:
            return False, "Either 'prompt' or 'messages' must be provided"
        
        # 验证 model 不为空
        if not request.model:
            return False, "Model name is required"
        
        # OneRouter 不支持异步模式
        if request.async_mode:
            return False, "OneRouter does not support async mode"
        
        return True, None

    def _build_openai_request(self, request: GenerateRequest) -> dict[str, Any]:
        """
        将统一请求转换为 OpenAI chat completions 格式
        
        Args:
            request: 统一格式的生成请求
        
        Returns:
            dict: OpenAI chat completions 请求格式
        """
        # 构建 messages
        if request.messages:
            messages = [
                {"role": msg.role, "content": msg.content}
                for msg in request.messages
            ]
        else:
            # 将 prompt 转换为 user message
            messages = [{"role": "user", "content": request.prompt}]

        openai_request: dict[str, Any] = {
            "model": request.model,
            "messages": messages,
        }

        # 添加可选参数
        if "temperature" in request.parameters:
            openai_request["temperature"] = request.parameters["temperature"]
        if "max_tokens" in request.parameters:
            openai_request["max_tokens"] = request.parameters["max_tokens"]
        if "top_p" in request.parameters:
            openai_request["top_p"] = request.parameters["top_p"]
        if "stream" in request.parameters:
            openai_request["stream"] = request.parameters["stream"]
        if "stop" in request.parameters:
            openai_request["stop"] = request.parameters["stop"]
        if "presence_penalty" in request.parameters:
            openai_request["presence_penalty"] = request.parameters["presence_penalty"]
        if "frequency_penalty" in request.parameters:
            openai_request["frequency_penalty"] = request.parameters["frequency_penalty"]

        return openai_request

    def _parse_success_response(
        self,
        request_id: str,
        model: str,
        response_data: dict[str, Any],
    ) -> GenerateResponse:
        """
        解析成功的 OpenAI 响应
        
        Args:
            request_id: 请求 ID
            model: 模型名称
            response_data: OpenAI API 响应数据
        
        Returns:
            GenerateResponse: 统一格式的成功响应
        """
        # 提取生成内容
        choices = response_data.get("choices", [])
        content = ""
        if choices:
            message = choices[0].get("message", {})
            content = message.get("content", "")

        # 提取 usage 信息
        usage_data = response_data.get("usage", {})
        usage = UsageInfo(
            prompt_tokens=usage_data.get("prompt_tokens", 0),
            completion_tokens=usage_data.get("completion_tokens", 0),
            total_tokens=usage_data.get("total_tokens", 0),
        )

        return GenerateResponse.completed(
            request_id=request_id,
            provider=self.provider_name,
            model=model,
            content=content,
            usage=usage,
        )

    def _parse_error_response(
        self,
        request_id: str,
        model: str,
        status_code: int,
        response_data: dict[str, Any],
    ) -> GenerateResponse:
        """
        解析错误的 OpenAI 响应
        
        Args:
            request_id: 请求 ID
            model: 模型名称
            status_code: HTTP 状态码
            response_data: 错误响应数据
        
        Returns:
            GenerateResponse: 统一格式的错误响应
        """
        # 提取错误信息
        error = response_data.get("error", {})
        error_message = error.get("message", f"HTTP {status_code} error")
        error_type = error.get("type", "api_error")

        # 映射错误码
        error_code = self._map_error_code(status_code, error_type)

        return GenerateResponse.failed(
            request_id=request_id,
            provider=self.provider_name,
            model=model,
            error_code=error_code,
            error_message=error_message,
        )

    def _map_error_code(self, status_code: int, error_type: str) -> str:
        """
        将 HTTP 状态码和错误类型映射为统一错误码
        
        Args:
            status_code: HTTP 状态码
            error_type: OpenAI 错误类型
        
        Returns:
            str: 统一错误码
        """
        if status_code == 401:
            return "INVALID_API_KEY"
        elif status_code == 403:
            return "FORBIDDEN"
        elif status_code == 404:
            return "MODEL_NOT_FOUND"
        elif status_code == 429:
            return "RATE_LIMITED"
        elif status_code >= 500:
            return "PROVIDER_ERROR"
        else:
            return "PROVIDER_ERROR"
