"""
Wavespeed 适配器 - 异步任务模式

Requirements:
- 2.2: THE Gateway SHALL 支持 Wavespeed 提供商的 API 调用
- 1.4: THE Provider_Adapter SHALL 将统一请求格式转换为 Provider 特定的 API 格式
- 1.5: THE Provider_Adapter SHALL 将 Provider 响应转换为统一的响应格式返回给 Client_App
"""

import uuid
from typing import Any, Optional

import httpx

from app.adapters.base import ProviderAdapter
from app.models.request import GenerateRequest
from app.models.response import GenerateResponse, UsageInfo


class WavespeedAdapter(ProviderAdapter):
    """
    Wavespeed 适配器 - 异步任务模式
    
    Wavespeed 使用异步任务模式，提交任务后返回 task_id，
    需要通过轮询或回调获取结果。
    
    API 格式:
    - Submit: POST /api/v1/generate - 提交生成任务
    - Query: GET /api/v1/tasks/{task_id} - 查询任务状态
    - Auth: Bearer token in Authorization header
    
    Requirements:
    - 2.2: 支持 Wavespeed 提供商的 API 调用
    - 1.4: 将统一请求格式转换为 Wavespeed 任务提交格式
    - 1.5: 将 Wavespeed 响应转换为统一的 GenerateResponse 格式
    """

    BASE_URL = "https://api.wavespeed.ai"
    DEFAULT_TIMEOUT = 60.0
    # 同步模式下轮询任务状态的最大次数
    MAX_POLL_ATTEMPTS = 30
    # 轮询间隔（秒）
    POLL_INTERVAL = 2.0

    @property
    def provider_name(self) -> str:
        """返回提供商名称"""
        return "wavespeed"

    async def generate(
        self,
        request: GenerateRequest,
        credential: dict[str, Any],
    ) -> GenerateResponse:
        """
        执行生成请求
        
        将统一的 GenerateRequest 转换为 Wavespeed 任务提交格式，
        调用 Wavespeed API 提交任务。
        
        - 异步模式: 返回 task_id，客户端后续查询结果
        - 同步模式: 轮询等待任务完成后返回结果
        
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

        # 构建 Wavespeed 格式的请求
        wavespeed_request = self._build_wavespeed_request(request)

        # 提交任务
        try:
            async with httpx.AsyncClient(timeout=self.DEFAULT_TIMEOUT) as client:
                response = await client.post(
                    f"{self.BASE_URL}/api/v1/generate",
                    json=wavespeed_request,
                    headers=self._build_headers(api_key),
                )

            # 处理提交响应
            if response.status_code in (200, 201, 202):
                response_data = response.json()
                task_id = response_data.get("task_id") or response_data.get("id")
                
                if not task_id:
                    return GenerateResponse.failed(
                        request_id=request_id,
                        provider=self.provider_name,
                        model=request.model,
                        error_code="INVALID_RESPONSE",
                        error_message="No task_id in response",
                    )

                # 异步模式：直接返回 task_id
                if request.async_mode:
                    return GenerateResponse.pending(
                        request_id=request_id,
                        provider=self.provider_name,
                        model=request.model,
                        task_id=task_id,
                    )

                # 同步模式：轮询等待结果
                return await self._poll_task_result(
                    task_id=task_id,
                    request_id=request_id,
                    model=request.model,
                    credential=credential,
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
                error_message="Request to Wavespeed timed out",
            )
        except httpx.RequestError as e:
            return GenerateResponse.failed(
                request_id=request_id,
                provider=self.provider_name,
                model=request.model,
                error_code="PROVIDER_UNAVAILABLE",
                error_message=f"Failed to connect to Wavespeed: {str(e)}",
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
        
        查询 Wavespeed 异步任务的执行状态和结果。
        
        Args:
            task_id: 异步任务 ID (由 generate() 在异步模式下返回)
            credential: Provider 认证凭据，需包含 "api_key" 字段
        
        Returns:
            GenerateResponse: 任务状态响应
        """
        request_id = str(uuid.uuid4())
        
        # 验证凭据
        api_key = credential.get("api_key")
        if not api_key:
            return GenerateResponse.failed(
                request_id=request_id,
                provider=self.provider_name,
                model="unknown",
                error_code="INVALID_CREDENTIAL",
                error_message="Missing 'api_key' in credential",
            )

        try:
            async with httpx.AsyncClient(timeout=self.DEFAULT_TIMEOUT) as client:
                response = await client.get(
                    f"{self.BASE_URL}/api/v1/tasks/{task_id}",
                    headers=self._build_headers(api_key),
                )

            if response.status_code == 200:
                return self._parse_task_response(
                    request_id=request_id,
                    task_id=task_id,
                    response_data=response.json(),
                )
            elif response.status_code == 404:
                return GenerateResponse.failed(
                    request_id=request_id,
                    provider=self.provider_name,
                    model="unknown",
                    error_code="TASK_NOT_FOUND",
                    error_message=f"Task '{task_id}' not found",
                )
            else:
                return self._parse_error_response(
                    request_id=request_id,
                    model="unknown",
                    status_code=response.status_code,
                    response_data=response.json() if response.content else {},
                )

        except httpx.TimeoutException:
            return GenerateResponse.failed(
                request_id=request_id,
                provider=self.provider_name,
                model="unknown",
                error_code="PROVIDER_TIMEOUT",
                error_message="Request to Wavespeed timed out",
            )
        except httpx.RequestError as e:
            return GenerateResponse.failed(
                request_id=request_id,
                provider=self.provider_name,
                model="unknown",
                error_code="PROVIDER_UNAVAILABLE",
                error_message=f"Failed to connect to Wavespeed: {str(e)}",
            )
        except Exception as e:
            return GenerateResponse.failed(
                request_id=request_id,
                provider=self.provider_name,
                model="unknown",
                error_code="INTERNAL_ERROR",
                error_message=f"Unexpected error: {str(e)}",
            )

    def validate_request(self, request: GenerateRequest) -> tuple[bool, Optional[str]]:
        """
        验证请求参数是否符合 Wavespeed 要求
        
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
        
        return True, None

    def _build_headers(self, api_key: str) -> dict[str, str]:
        """
        构建请求头
        
        Args:
            api_key: API 密钥
        
        Returns:
            dict: 请求头
        """
        return {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

    def _build_wavespeed_request(self, request: GenerateRequest) -> dict[str, Any]:
        """
        将统一请求转换为 Wavespeed 任务提交格式
        
        Args:
            request: 统一格式的生成请求
        
        Returns:
            dict: Wavespeed 任务提交请求格式
        """
        # 构建 prompt 内容
        if request.messages:
            # 将 messages 转换为单一 prompt
            prompt_parts = []
            for msg in request.messages:
                if msg.role == "system":
                    prompt_parts.append(f"System: {msg.content}")
                elif msg.role == "user":
                    prompt_parts.append(f"User: {msg.content}")
                elif msg.role == "assistant":
                    prompt_parts.append(f"Assistant: {msg.content}")
            prompt = "\n".join(prompt_parts)
        else:
            prompt = request.prompt

        wavespeed_request: dict[str, Any] = {
            "model": request.model,
            "prompt": prompt,
        }

        # 添加可选参数
        if "temperature" in request.parameters:
            wavespeed_request["temperature"] = request.parameters["temperature"]
        if "max_tokens" in request.parameters:
            wavespeed_request["max_tokens"] = request.parameters["max_tokens"]
        if "top_p" in request.parameters:
            wavespeed_request["top_p"] = request.parameters["top_p"]
        if "seed" in request.parameters:
            wavespeed_request["seed"] = request.parameters["seed"]

        return wavespeed_request

    async def _poll_task_result(
        self,
        task_id: str,
        request_id: str,
        model: str,
        credential: dict[str, Any],
    ) -> GenerateResponse:
        """
        轮询等待任务完成
        
        Args:
            task_id: 任务 ID
            request_id: 请求 ID
            model: 模型名称
            credential: 认证凭据
        
        Returns:
            GenerateResponse: 任务结果
        """
        import asyncio
        
        api_key = credential.get("api_key")
        
        for _ in range(self.MAX_POLL_ATTEMPTS):
            try:
                async with httpx.AsyncClient(timeout=self.DEFAULT_TIMEOUT) as client:
                    response = await client.get(
                        f"{self.BASE_URL}/api/v1/tasks/{task_id}",
                        headers=self._build_headers(api_key),
                    )

                if response.status_code == 200:
                    task_response = self._parse_task_response(
                        request_id=request_id,
                        task_id=task_id,
                        response_data=response.json(),
                    )
                    
                    # 如果任务完成或失败，返回结果
                    if task_response.status in ("completed", "failed"):
                        return task_response
                    
                    # 任务仍在进行中，等待后继续轮询
                    await asyncio.sleep(self.POLL_INTERVAL)
                else:
                    return self._parse_error_response(
                        request_id=request_id,
                        model=model,
                        status_code=response.status_code,
                        response_data=response.json() if response.content else {},
                    )

            except httpx.TimeoutException:
                # 单次查询超时，继续尝试
                await asyncio.sleep(self.POLL_INTERVAL)
            except httpx.RequestError:
                # 网络错误，继续尝试
                await asyncio.sleep(self.POLL_INTERVAL)

        # 超过最大轮询次数
        return GenerateResponse.failed(
            request_id=request_id,
            provider=self.provider_name,
            model=model,
            error_code="TASK_TIMEOUT",
            error_message=f"Task '{task_id}' did not complete within timeout",
        )

    def _parse_task_response(
        self,
        request_id: str,
        task_id: str,
        response_data: dict[str, Any],
    ) -> GenerateResponse:
        """
        解析任务状态响应
        
        Args:
            request_id: 请求 ID
            task_id: 任务 ID
            response_data: Wavespeed API 响应数据
        
        Returns:
            GenerateResponse: 统一格式的响应
        """
        status = response_data.get("status", "").lower()
        model = response_data.get("model", "unknown")
        
        # 映射 Wavespeed 状态到统一状态
        if status in ("completed", "success", "done"):
            # 提取生成内容
            content = response_data.get("output") or response_data.get("result") or response_data.get("content", "")
            
            # 提取 usage 信息
            usage_data = response_data.get("usage", {})
            usage = None
            if usage_data:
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
        
        elif status in ("failed", "error"):
            error_message = response_data.get("error") or response_data.get("message", "Task failed")
            return GenerateResponse.failed(
                request_id=request_id,
                provider=self.provider_name,
                model=model,
                error_code="TASK_FAILED",
                error_message=error_message,
            )
        
        else:
            # 任务仍在进行中 (pending, processing, running, etc.)
            return GenerateResponse.pending(
                request_id=request_id,
                provider=self.provider_name,
                model=model,
                task_id=task_id,
            )

    def _parse_error_response(
        self,
        request_id: str,
        model: str,
        status_code: int,
        response_data: dict[str, Any],
    ) -> GenerateResponse:
        """
        解析错误响应
        
        Args:
            request_id: 请求 ID
            model: 模型名称
            status_code: HTTP 状态码
            response_data: 错误响应数据
        
        Returns:
            GenerateResponse: 统一格式的错误响应
        """
        # 提取错误信息
        error_message = (
            response_data.get("error") or 
            response_data.get("message") or 
            response_data.get("detail") or
            f"HTTP {status_code} error"
        )

        # 映射错误码
        error_code = self._map_error_code(status_code)

        return GenerateResponse.failed(
            request_id=request_id,
            provider=self.provider_name,
            model=model,
            error_code=error_code,
            error_message=error_message,
        )

    def _map_error_code(self, status_code: int) -> str:
        """
        将 HTTP 状态码映射为统一错误码
        
        Args:
            status_code: HTTP 状态码
        
        Returns:
            str: 统一错误码
        """
        if status_code == 401:
            return "INVALID_API_KEY"
        elif status_code == 403:
            return "FORBIDDEN"
        elif status_code == 404:
            return "NOT_FOUND"
        elif status_code == 429:
            return "RATE_LIMITED"
        elif status_code >= 500:
            return "PROVIDER_ERROR"
        else:
            return "PROVIDER_ERROR"
