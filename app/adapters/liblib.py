"""
LibLib 适配器 - AccessKey/SecretKey 签名认证

Requirements:
- 2.3: THE Gateway SHALL 支持 LibLib 提供商的 API 调用
- 1.4: THE Provider_Adapter SHALL 将统一请求格式转换为 Provider 特定的 API 格式
- 1.5: THE Provider_Adapter SHALL 将 Provider 响应转换为统一的响应格式返回给 Client_App
"""

import hashlib
import hmac
import time
import uuid
from typing import Any, Optional
from urllib.parse import urlencode

import httpx

from app.adapters.base import ProviderAdapter
from app.models.request import GenerateRequest
from app.models.response import GenerateResponse, UsageInfo


class LibLibAdapter(ProviderAdapter):
    """
    LibLib 适配器 - AccessKey/SecretKey 签名认证
    
    LibLib 使用 AccessKey + SecretKey 进行 HMAC-SHA256 签名认证，
    支持异步任务模式，提交任务后返回 generateUuid。
    
    API 格式:
    - Submit: POST /api/generate - 提交生成任务
    - Query: GET /api/generate/{generateUuid} - 查询任务状态
    - Auth: AccessKey + Timestamp + Signature in headers
    
    签名算法:
    1. 构造待签名字符串: method + path + timestamp + accessKey
    2. 使用 SecretKey 进行 HMAC-SHA256 签名
    3. 将签名结果转为十六进制字符串
    
    Requirements:
    - 2.3: 支持 LibLib 提供商的 API 调用
    - 1.4: 将统一请求格式转换为 LibLib 任务提交格式
    - 1.5: 将 LibLib 响应转换为统一的 GenerateResponse 格式
    """

    BASE_URL = "https://www.liblib.art/api"
    DEFAULT_TIMEOUT = 60.0
    MAX_POLL_ATTEMPTS = 30
    POLL_INTERVAL = 2.0

    @property
    def provider_name(self) -> str:
        """返回提供商名称"""
        return "liblib"

    async def generate(
        self,
        request: GenerateRequest,
        credential: dict[str, Any],
    ) -> GenerateResponse:
        """
        执行生成请求
        
        将统一的 GenerateRequest 转换为 LibLib 任务提交格式，
        调用 LibLib API 提交任务。
        
        Args:
            request: 统一格式的生成请求
            credential: Provider 认证凭据，需包含 "access_key" 和 "secret_key" 字段
        
        Returns:
            GenerateResponse: 统一格式的响应
        """
        request_id = str(uuid.uuid4())
        
        # 验证凭据
        access_key = credential.get("access_key")
        secret_key = credential.get("secret_key")
        if not access_key or not secret_key:
            return GenerateResponse.failed(
                request_id=request_id,
                provider=self.provider_name,
                model=request.model,
                error_code="INVALID_CREDENTIAL",
                error_message="Missing 'access_key' or 'secret_key' in credential",
            )

        # 构建 LibLib 格式的请求
        liblib_request = self._build_liblib_request(request)
        
        # 构建签名头
        path = "/api/generate"
        timestamp = str(int(time.time() * 1000))
        headers = self._build_signed_headers(
            method="POST",
            path=path,
            timestamp=timestamp,
            access_key=access_key,
            secret_key=secret_key,
        )

        # 提交任务
        try:
            async with httpx.AsyncClient(timeout=self.DEFAULT_TIMEOUT) as client:
                response = await client.post(
                    f"{self.BASE_URL}/generate",
                    json=liblib_request,
                    headers=headers,
                )

            # 处理提交响应
            if response.status_code in (200, 201, 202):
                response_data = response.json()
                
                # LibLib 返回 generateUuid 作为任务 ID
                task_id = (
                    response_data.get("generateUuid") or
                    response_data.get("data", {}).get("generateUuid") or
                    response_data.get("task_id") or
                    response_data.get("id")
                )
                
                if not task_id:
                    return GenerateResponse.failed(
                        request_id=request_id,
                        provider=self.provider_name,
                        model=request.model,
                        error_code="INVALID_RESPONSE",
                        error_message="No generateUuid in response",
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
                error_message="Request to LibLib timed out",
            )
        except httpx.RequestError as e:
            return GenerateResponse.failed(
                request_id=request_id,
                provider=self.provider_name,
                model=request.model,
                error_code="PROVIDER_UNAVAILABLE",
                error_message=f"Failed to connect to LibLib: {str(e)}",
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
        
        查询 LibLib 异步任务的执行状态和结果。
        
        Args:
            task_id: 异步任务 ID (generateUuid)
            credential: Provider 认证凭据
        
        Returns:
            GenerateResponse: 任务状态响应
        """
        request_id = str(uuid.uuid4())
        
        # 验证凭据
        access_key = credential.get("access_key")
        secret_key = credential.get("secret_key")
        if not access_key or not secret_key:
            return GenerateResponse.failed(
                request_id=request_id,
                provider=self.provider_name,
                model="unknown",
                error_code="INVALID_CREDENTIAL",
                error_message="Missing 'access_key' or 'secret_key' in credential",
            )

        # 构建签名头
        path = f"/api/generate/{task_id}"
        timestamp = str(int(time.time() * 1000))
        headers = self._build_signed_headers(
            method="GET",
            path=path,
            timestamp=timestamp,
            access_key=access_key,
            secret_key=secret_key,
        )

        try:
            async with httpx.AsyncClient(timeout=self.DEFAULT_TIMEOUT) as client:
                response = await client.get(
                    f"{self.BASE_URL}/generate/{task_id}",
                    headers=headers,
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
                error_message="Request to LibLib timed out",
            )
        except httpx.RequestError as e:
            return GenerateResponse.failed(
                request_id=request_id,
                provider=self.provider_name,
                model="unknown",
                error_code="PROVIDER_UNAVAILABLE",
                error_message=f"Failed to connect to LibLib: {str(e)}",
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
        验证请求参数是否符合 LibLib 要求
        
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

    def _generate_signature(
        self,
        method: str,
        path: str,
        timestamp: str,
        access_key: str,
        secret_key: str,
    ) -> str:
        """
        生成 HMAC-SHA256 签名
        
        签名算法:
        1. 构造待签名字符串: method + path + timestamp + accessKey
        2. 使用 SecretKey 进行 HMAC-SHA256 签名
        3. 将签名结果转为十六进制字符串
        
        Args:
            method: HTTP 方法 (GET/POST)
            path: 请求路径
            timestamp: 时间戳 (毫秒)
            access_key: AccessKey
            secret_key: SecretKey
        
        Returns:
            str: 签名字符串
        """
        # 构造待签名字符串
        string_to_sign = f"{method.upper()}\n{path}\n{timestamp}\n{access_key}"
        
        # HMAC-SHA256 签名
        signature = hmac.new(
            secret_key.encode("utf-8"),
            string_to_sign.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        
        return signature

    def _build_signed_headers(
        self,
        method: str,
        path: str,
        timestamp: str,
        access_key: str,
        secret_key: str,
    ) -> dict[str, str]:
        """
        构建带签名的请求头
        
        Args:
            method: HTTP 方法
            path: 请求路径
            timestamp: 时间戳
            access_key: AccessKey
            secret_key: SecretKey
        
        Returns:
            dict: 请求头
        """
        signature = self._generate_signature(
            method=method,
            path=path,
            timestamp=timestamp,
            access_key=access_key,
            secret_key=secret_key,
        )
        
        return {
            "Content-Type": "application/json",
            "X-Access-Key": access_key,
            "X-Timestamp": timestamp,
            "X-Signature": signature,
        }

    def _build_liblib_request(self, request: GenerateRequest) -> dict[str, Any]:
        """
        将统一请求转换为 LibLib 任务提交格式
        
        Args:
            request: 统一格式的生成请求
        
        Returns:
            dict: LibLib 任务提交请求格式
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

        liblib_request: dict[str, Any] = {
            "model": request.model,
            "prompt": prompt,
        }

        # 添加可选参数
        if "temperature" in request.parameters:
            liblib_request["temperature"] = request.parameters["temperature"]
        if "max_tokens" in request.parameters:
            liblib_request["max_tokens"] = request.parameters["max_tokens"]
        if "top_p" in request.parameters:
            liblib_request["top_p"] = request.parameters["top_p"]
        if "seed" in request.parameters:
            liblib_request["seed"] = request.parameters["seed"]
        if "negative_prompt" in request.parameters:
            liblib_request["negative_prompt"] = request.parameters["negative_prompt"]
        if "width" in request.parameters:
            liblib_request["width"] = request.parameters["width"]
        if "height" in request.parameters:
            liblib_request["height"] = request.parameters["height"]
        if "steps" in request.parameters:
            liblib_request["steps"] = request.parameters["steps"]
        if "cfg_scale" in request.parameters:
            liblib_request["cfg_scale"] = request.parameters["cfg_scale"]

        return liblib_request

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
            task_id: 任务 ID (generateUuid)
            request_id: 请求 ID
            model: 模型名称
            credential: 认证凭据
        
        Returns:
            GenerateResponse: 任务结果
        """
        import asyncio
        
        access_key = credential.get("access_key")
        secret_key = credential.get("secret_key")
        
        for _ in range(self.MAX_POLL_ATTEMPTS):
            try:
                path = f"/api/generate/{task_id}"
                timestamp = str(int(time.time() * 1000))
                headers = self._build_signed_headers(
                    method="GET",
                    path=path,
                    timestamp=timestamp,
                    access_key=access_key,
                    secret_key=secret_key,
                )
                
                async with httpx.AsyncClient(timeout=self.DEFAULT_TIMEOUT) as client:
                    response = await client.get(
                        f"{self.BASE_URL}/generate/{task_id}",
                        headers=headers,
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
                await asyncio.sleep(self.POLL_INTERVAL)
            except httpx.RequestError:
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
            response_data: LibLib API 响应数据
        
        Returns:
            GenerateResponse: 统一格式的响应
        """
        # LibLib 可能将数据包装在 data 字段中
        data = response_data.get("data", response_data)
        
        status = (data.get("status") or data.get("state") or "").lower()
        model = data.get("model", "unknown")
        
        # 映射 LibLib 状态到统一状态
        if status in ("completed", "success", "done", "finished"):
            # 提取生成内容 (可能是图片 URL 或文本)
            content = (
                data.get("output") or
                data.get("result") or
                data.get("content") or
                data.get("images", [None])[0] or
                data.get("url") or
                ""
            )
            
            # 如果是列表，取第一个
            if isinstance(content, list) and content:
                content = content[0]
            
            # 提取 usage 信息
            usage_data = data.get("usage", {})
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
                content=str(content) if content else "",
                usage=usage,
            )
        
        elif status in ("failed", "error"):
            error_message = (
                data.get("error") or
                data.get("message") or
                data.get("errorMessage") or
                "Task failed"
            )
            return GenerateResponse.failed(
                request_id=request_id,
                provider=self.provider_name,
                model=model,
                error_code="TASK_FAILED",
                error_message=error_message,
            )
        
        else:
            # 任务仍在进行中 (pending, processing, running, queued, etc.)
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
            response_data.get("errorMessage") or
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
