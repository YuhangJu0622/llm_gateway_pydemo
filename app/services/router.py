"""
请求路由器 - 根据请求选择合适的 Provider 适配器

Requirements:
- 1.3: WHEN 请求指定特定 Provider 时, THE Request_Router SHALL 将请求路由到对应的 Provider_Adapter
- 7.1: WHEN 请求明确指定 Provider 时, THE Request_Router SHALL 直接路由到指定 Provider
- 7.2: WHERE 配置了默认 Provider, THE Request_Router SHALL 在未指定 Provider 时使用默认配置
"""

from typing import Optional

from app.adapters.base import ProviderAdapter
from app.config import Settings, get_settings
from app.models.request import GenerateRequest


class ProviderNotFoundError(Exception):
    """Provider 不存在或不支持时抛出的异常"""

    def __init__(self, provider: str, available_providers: list[str]):
        self.provider = provider
        self.available_providers = available_providers
        super().__init__(
            f"Provider '{provider}' not found. Available providers: {available_providers}"
        )


class NoProviderSpecifiedError(Exception):
    """未指定 Provider 且没有配置默认 Provider 时抛出的异常"""

    def __init__(self):
        super().__init__(
            "No provider specified in request and no default provider configured"
        )


class RequestRouter:
    """
    请求路由器
    
    根据请求中的 provider 字段或默认配置选择合适的 Provider 适配器。
    
    Requirements:
    - 1.3: 将请求路由到对应的 Provider_Adapter
    - 7.1: 直接路由到指定 Provider
    - 7.2: 未指定 Provider 时使用默认配置
    """

    def __init__(
        self,
        adapters: dict[str, ProviderAdapter],
        settings: Optional[Settings] = None,
    ):
        """
        初始化路由器
        
        Args:
            adapters: Provider 名称到适配器实例的映射
            settings: 配置对象，为 None 时使用全局配置
        """
        self.adapters = adapters
        self.settings = settings or get_settings()

    def route(self, request: GenerateRequest) -> ProviderAdapter:
        """
        根据请求选择适配器
        
        Requirements:
        - 7.1: 请求明确指定 Provider 时，直接路由到指定 Provider
        - 7.2: 未指定 Provider 时，使用默认配置
        
        Args:
            request: 生成请求
        
        Returns:
            ProviderAdapter: 对应的 Provider 适配器
        
        Raises:
            ProviderNotFoundError: 指定的 Provider 不存在
            NoProviderSpecifiedError: 未指定 Provider 且没有默认配置
        """
        provider = self._resolve_provider(request.provider)
        return self._get_adapter(provider)

    def _resolve_provider(self, provider: Optional[str]) -> str:
        """
        解析最终使用的 Provider
        
        Args:
            provider: 请求中指定的 Provider，可能为 None
        
        Returns:
            str: 最终使用的 Provider 名称
        
        Raises:
            NoProviderSpecifiedError: 未指定且无默认配置
        """
        if provider:
            return provider
        
        # 使用默认 Provider
        if self.settings.default_provider:
            return self.settings.default_provider
        
        raise NoProviderSpecifiedError()

    def _get_adapter(self, provider: str) -> ProviderAdapter:
        """
        获取指定 Provider 的适配器
        
        Args:
            provider: Provider 名称
        
        Returns:
            ProviderAdapter: 对应的适配器实例
        
        Raises:
            ProviderNotFoundError: Provider 不存在
        """
        if provider not in self.adapters:
            raise ProviderNotFoundError(provider, self.get_available_providers())
        return self.adapters[provider]

    def get_available_providers(self) -> list[str]:
        """
        返回可用的提供商列表
        
        Returns:
            list[str]: 已注册的 Provider 名称列表
        """
        return list(self.adapters.keys())

    def get_default_provider(self) -> Optional[str]:
        """
        返回默认 Provider
        
        Returns:
            Optional[str]: 默认 Provider 名称，未配置时返回 None
        """
        return self.settings.default_provider

    def has_provider(self, provider: str) -> bool:
        """
        检查是否支持指定的 Provider
        
        Args:
            provider: Provider 名称
        
        Returns:
            bool: 是否支持
        """
        return provider in self.adapters
