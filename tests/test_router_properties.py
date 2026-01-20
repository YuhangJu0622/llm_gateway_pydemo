"""
Property-based tests for Request Router.

**Property 2: Provider Routing Correctness**
*For any* request specifying a valid provider name, THE Request_Router SHALL return
the corresponding Provider_Adapter for that provider.

**Property 15: Default Provider Routing**
*For any* request without explicit provider specification, WHERE a default provider
is configured, THE Router SHALL use the default provider.

**Validates: Requirements 1.3, 7.1, 7.2**
- 1.3: WHEN 请求指定特定 Provider 时, THE Request_Router SHALL 将请求路由到对应的 Provider_Adapter
- 7.1: WHEN 请求明确指定 Provider 时, THE Request_Router SHALL 直接路由到指定 Provider
- 7.2: WHERE 配置了默认 Provider, THE Request_Router SHALL 在未指定 Provider 时使用默认配置
"""

import pytest
from hypothesis import given, strategies as st, assume, settings
from typing import Optional

from app.services.router import RequestRouter, ProviderNotFoundError, NoProviderSpecifiedError
from app.adapters.base import ProviderAdapter
from app.adapters.onerouter import OneRouterAdapter
from app.adapters.wavespeed import WavespeedAdapter
from app.adapters.liblib import LibLibAdapter
from app.models.request import GenerateRequest
from app.config import Settings


# Test adapters
def create_test_adapters() -> dict[str, ProviderAdapter]:
    """Create a dictionary of test adapters."""
    return {
        "onerouter": OneRouterAdapter(),
        "wavespeed": WavespeedAdapter(),
        "liblib": LibLibAdapter(),
    }


# Strategies
valid_provider_names = st.sampled_from(["onerouter", "wavespeed", "liblib"])
invalid_provider_names = st.text(min_size=1, max_size=50).filter(
    lambda x: x.strip() and x not in ["onerouter", "wavespeed", "liblib"]
)
valid_models = st.text(min_size=1, max_size=50).filter(lambda x: x.strip())
valid_prompts = st.text(min_size=1, max_size=200).filter(lambda x: x.strip())


class TestProviderRoutingCorrectness:
    """
    Property 2: Provider Routing Correctness
    
    *For any* request specifying a valid provider name, THE Request_Router SHALL
    return the corresponding Provider_Adapter for that provider.
    
    **Validates: Requirements 1.3, 7.1**
    """

    @given(
        provider=valid_provider_names,
        model=valid_models,
        prompt=valid_prompts,
    )
    @settings(max_examples=100)
    def test_valid_provider_returns_correct_adapter(self, provider, model, prompt):
        """
        Property: Specifying a valid provider returns the corresponding adapter.
        
        **Validates: Requirements 1.3, 7.1**
        """
        adapters = create_test_adapters()
        router = RequestRouter(adapters=adapters, settings=Settings(default_provider=None))
        
        request = GenerateRequest(
            provider=provider,
            model=model,
            prompt=prompt,
        )
        
        adapter = router.route(request)
        
        # The returned adapter should be for the requested provider
        assert adapter.provider_name == provider
        assert adapter is adapters[provider]

    @given(
        provider=invalid_provider_names,
        model=valid_models,
        prompt=valid_prompts,
    )
    @settings(max_examples=100)
    def test_invalid_provider_raises_error(self, provider, model, prompt):
        """
        Property: Specifying an invalid provider raises ProviderNotFoundError.
        
        **Validates: Requirements 1.3**
        """
        adapters = create_test_adapters()
        router = RequestRouter(adapters=adapters, settings=Settings(default_provider=None))
        
        request = GenerateRequest(
            provider=provider,
            model=model,
            prompt=prompt,
        )
        
        with pytest.raises(ProviderNotFoundError) as exc_info:
            router.route(request)
        
        # Error should contain the invalid provider name
        assert exc_info.value.provider == provider
        # Error should list available providers
        assert set(exc_info.value.available_providers) == set(adapters.keys())

    @given(provider=valid_provider_names)
    @settings(max_examples=100)
    def test_has_provider_returns_true_for_valid_providers(self, provider):
        """
        Property: has_provider returns True for all registered providers.
        
        **Validates: Requirements 1.3**
        """
        adapters = create_test_adapters()
        router = RequestRouter(adapters=adapters, settings=Settings(default_provider=None))
        
        assert router.has_provider(provider) is True

    @given(provider=invalid_provider_names)
    @settings(max_examples=100)
    def test_has_provider_returns_false_for_invalid_providers(self, provider):
        """
        Property: has_provider returns False for unregistered providers.
        
        **Validates: Requirements 1.3**
        """
        adapters = create_test_adapters()
        router = RequestRouter(adapters=adapters, settings=Settings(default_provider=None))
        
        assert router.has_provider(provider) is False

    @given(
        providers=st.lists(valid_provider_names, min_size=1, max_size=3, unique=True),
        model=valid_models,
        prompt=valid_prompts,
    )
    @settings(max_examples=100)
    def test_routing_is_deterministic(self, providers, model, prompt):
        """
        Property: Routing the same request multiple times returns the same adapter.
        
        **Validates: Requirements 1.3, 7.1**
        """
        adapters = create_test_adapters()
        router = RequestRouter(adapters=adapters, settings=Settings(default_provider=None))
        
        for provider in providers:
            request = GenerateRequest(
                provider=provider,
                model=model,
                prompt=prompt,
            )
            
            adapter1 = router.route(request)
            adapter2 = router.route(request)
            
            assert adapter1 is adapter2
            assert adapter1.provider_name == provider


class TestDefaultProviderRouting:
    """
    Property 15: Default Provider Routing
    
    *For any* request without explicit provider specification, WHERE a default
    provider is configured, THE Router SHALL use the default provider.
    
    **Validates: Requirements 7.2**
    """

    @given(
        default_provider=valid_provider_names,
        model=valid_models,
        prompt=valid_prompts,
    )
    @settings(max_examples=100)
    def test_no_provider_uses_default(self, default_provider, model, prompt):
        """
        Property: Request without provider uses the configured default provider.
        
        **Validates: Requirements 7.2**
        """
        adapters = create_test_adapters()
        test_settings = Settings(default_provider=default_provider)
        router = RequestRouter(adapters=adapters, settings=test_settings)
        
        # Request without provider specified
        request = GenerateRequest(
            provider=None,
            model=model,
            prompt=prompt,
        )
        
        adapter = router.route(request)
        
        # Should use the default provider
        assert adapter.provider_name == default_provider
        assert adapter is adapters[default_provider]

    @given(
        model=valid_models,
        prompt=valid_prompts,
    )
    @settings(max_examples=100)
    def test_no_provider_no_default_raises_error(self, model, prompt):
        """
        Property: Request without provider and no default configured raises error.
        
        **Validates: Requirements 7.2**
        """
        adapters = create_test_adapters()
        test_settings = Settings(default_provider=None)
        router = RequestRouter(adapters=adapters, settings=test_settings)
        
        # Request without provider specified
        request = GenerateRequest(
            provider=None,
            model=model,
            prompt=prompt,
        )
        
        with pytest.raises(NoProviderSpecifiedError):
            router.route(request)

    @given(
        explicit_provider=valid_provider_names,
        default_provider=valid_provider_names,
        model=valid_models,
        prompt=valid_prompts,
    )
    @settings(max_examples=100)
    def test_explicit_provider_overrides_default(self, explicit_provider, default_provider, model, prompt):
        """
        Property: Explicit provider in request overrides the default provider.
        
        **Validates: Requirements 7.1, 7.2**
        """
        adapters = create_test_adapters()
        test_settings = Settings(default_provider=default_provider)
        router = RequestRouter(adapters=adapters, settings=test_settings)
        
        # Request with explicit provider
        request = GenerateRequest(
            provider=explicit_provider,
            model=model,
            prompt=prompt,
        )
        
        adapter = router.route(request)
        
        # Should use the explicit provider, not the default
        assert adapter.provider_name == explicit_provider

    @given(default_provider=valid_provider_names)
    @settings(max_examples=100)
    def test_get_default_provider_returns_configured_value(self, default_provider):
        """
        Property: get_default_provider returns the configured default provider.
        
        **Validates: Requirements 7.2**
        """
        adapters = create_test_adapters()
        test_settings = Settings(default_provider=default_provider)
        router = RequestRouter(adapters=adapters, settings=test_settings)
        
        assert router.get_default_provider() == default_provider

    def test_get_default_provider_returns_none_when_not_configured(self):
        """
        Property: get_default_provider returns None when no default is configured.
        
        **Validates: Requirements 7.2**
        """
        adapters = create_test_adapters()
        test_settings = Settings(default_provider=None)
        router = RequestRouter(adapters=adapters, settings=test_settings)
        
        assert router.get_default_provider() is None

    def test_get_available_providers_returns_all_registered(self):
        """
        Property: get_available_providers returns all registered provider names.
        
        **Validates: Requirements 1.3**
        """
        adapters = create_test_adapters()
        router = RequestRouter(adapters=adapters, settings=Settings(default_provider=None))
        
        available = router.get_available_providers()
        
        assert set(available) == {"onerouter", "wavespeed", "liblib"}
