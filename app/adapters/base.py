"""
Provider 适配器基类

Requirements:
- 1.4: THE Provider_Adapter SHALL 将统一请求格式转换为 Provider 特定的 API 格式
- 1.5: THE Provider_Adapter SHALL 将 Provider 响应转换为统一的响应格式返回给 Client_App
- 2.4: WHEN 添加新的 Provider 时, THE Gateway SHALL 通过实现 Provider_Adapter 接口来扩展支持
"""

from abc import ABC, abstractmethod
from typing import Any, Optional

from app.models.request import GenerateRequest
from app.models.response import GenerateResponse


class ProviderAdapter(ABC):
    """
    Provider 适配器抽象基类
    
    所有 Provider 适配器必须继承此类并实现抽象方法。
    适配器负责:
    1. 将统一的 GenerateRequest 转换为 Provider 特定格式
    2. 将 Provider 响应转换为统一的 GenerateResponse
    3. 处理异步任务状态查询
    
    Requirements:
    - 1.4: 将统一请求格式转换为 Provider 特定的 API 格式
    - 1.5: 将 Provider 响应转换为统一的响应格式
    - 2.4: 通过实现此接口来扩展支持新的 Provider
    """

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """
        返回提供商名称
        
        Returns:
            str: 提供商的唯一标识符 (如 "onerouter", "wavespeed", "liblib")
        """
        pass

    @abstractmethod
    async def generate(
        self,
        request: GenerateRequest,
        credential: dict[str, Any],
    ) -> GenerateResponse:
        """
        执行生成请求
        
        将统一的 GenerateRequest 转换为 Provider 特定格式，
        调用 Provider API，并将响应转换为统一的 GenerateResponse。
        
        Args:
            request: 统一格式的生成请求
            credential: Provider 认证凭据 (如 API Key, AccessKey/SecretKey 等)
        
        Returns:
            GenerateResponse: 统一格式的响应
            - 同步模式: status="completed", content 包含生成内容
            - 异步模式: status="pending", task_id 包含任务 ID
            - 失败时: status="failed", error 包含错误信息
        
        Raises:
            ProviderError: Provider API 调用失败时抛出
        """
        pass

    @abstractmethod
    async def get_task_status(
        self,
        task_id: str,
        credential: dict[str, Any],
    ) -> GenerateResponse:
        """
        查询异步任务状态
        
        用于查询异步模式下提交的任务的执行状态和结果。
        
        Args:
            task_id: 异步任务 ID (由 generate() 在异步模式下返回)
            credential: Provider 认证凭据
        
        Returns:
            GenerateResponse: 任务状态响应
            - 任务完成: status="completed", content 包含生成内容
            - 任务进行中: status="pending"
            - 任务失败: status="failed", error 包含错误信息
        
        Raises:
            ProviderError: 查询失败时抛出
        """
        pass

    def validate_request(self, request: GenerateRequest) -> tuple[bool, Optional[str]]:
        """
        验证请求参数是否符合 Provider 要求
        
        子类可以重写此方法以添加 Provider 特定的验证逻辑。
        默认实现返回验证通过。
        
        Args:
            request: 待验证的生成请求
        
        Returns:
            tuple[bool, Optional[str]]: 
                - (True, None) 表示验证通过
                - (False, error_message) 表示验证失败及原因
        """
        return True, None

    def get_supported_models(self) -> list[str]:
        """
        返回该 Provider 支持的模型列表
        
        子类可以重写此方法以返回具体支持的模型。
        默认返回空列表表示不限制模型。
        
        Returns:
            list[str]: 支持的模型名称列表，空列表表示不限制
        """
        return []

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}(provider={self.provider_name})>"
