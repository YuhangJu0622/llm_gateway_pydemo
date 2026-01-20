"""
Property-based tests for request models.

**Validates: Requirements 1.2**
- WHEN Client_App 发送请求时, THE Gateway SHALL 接受包含 provider、model、prompt 等参数的标准请求格式
"""

import pytest
from hypothesis import given, strategies as st, assume
from pydantic import ValidationError

from app.models.request import GenerateRequest, Message, ChatCompletionRequest


# Strategies for generating valid data
valid_providers = st.sampled_from(["onerouter", "wavespeed", "liblib", None])
valid_models = st.text(min_size=1, max_size=100).filter(lambda x: x.strip())
valid_prompts = st.text(min_size=1, max_size=1000).filter(lambda x: x.strip())
valid_roles = st.sampled_from(["system", "user", "assistant"])
valid_message_content = st.text(min_size=1, max_size=500).filter(lambda x: x.strip())

valid_message = st.builds(
    Message,
    role=valid_roles,
    content=valid_message_content,
)

valid_messages_list = st.lists(valid_message, min_size=1, max_size=5)

valid_parameters = st.fixed_dictionaries({}, optional={
    "temperature": st.floats(min_value=0, max_value=2),
    "max_tokens": st.integers(min_value=1, max_value=4096),
    "top_p": st.floats(min_value=0, max_value=1),
})


class TestRequestFormatValidation:
    """
    Property 1: Request Format Validation
    
    *For any* valid request containing provider, model, and prompt/messages fields,
    THE Gateway SHALL accept the request without format errors.
    
    **Validates: Requirements 1.2**
    """

    @given(
        provider=valid_providers,
        model=valid_models,
        prompt=valid_prompts,
        parameters=valid_parameters,
        async_mode=st.booleans(),
    )
    def test_valid_request_with_prompt_accepted(
        self, provider, model, prompt, parameters, async_mode
    ):
        """
        Property: Valid requests with prompt field are accepted.
        
        **Validates: Requirements 1.2**
        """
        request = GenerateRequest(
            provider=provider,
            model=model,
            prompt=prompt,
            parameters=parameters,
            async_mode=async_mode,
        )
        
        assert request.model == model
        assert request.prompt == prompt
        assert request.provider == provider
        assert request.parameters == parameters
        assert request.async_mode == async_mode

    @given(
        provider=valid_providers,
        model=valid_models,
        messages=valid_messages_list,
        parameters=valid_parameters,
        async_mode=st.booleans(),
    )
    def test_valid_request_with_messages_accepted(
        self, provider, model, messages, parameters, async_mode
    ):
        """
        Property: Valid requests with messages field are accepted.
        
        **Validates: Requirements 1.2**
        """
        request = GenerateRequest(
            provider=provider,
            model=model,
            messages=messages,
            parameters=parameters,
            async_mode=async_mode,
        )
        
        assert request.model == model
        assert request.messages == messages
        assert request.provider == provider

    @given(model=valid_models)
    def test_request_requires_prompt_or_messages(self, model):
        """
        Property: Requests without prompt or messages are rejected.
        
        **Validates: Requirements 1.2**
        """
        with pytest.raises(ValidationError):
            GenerateRequest(model=model)

    @given(
        model=valid_models,
        prompt=valid_prompts,
        messages=valid_messages_list,
    )
    def test_request_rejects_both_prompt_and_messages(self, model, prompt, messages):
        """
        Property: Requests with both prompt and messages are rejected.
        
        **Validates: Requirements 1.2**
        """
        with pytest.raises(ValidationError):
            GenerateRequest(model=model, prompt=prompt, messages=messages)

    @given(provider=valid_providers, prompt=valid_prompts)
    def test_request_requires_model(self, provider, prompt):
        """
        Property: Requests without model field are rejected.
        
        **Validates: Requirements 1.2**
        """
        with pytest.raises(ValidationError):
            GenerateRequest(provider=provider, prompt=prompt)


class TestChatCompletionRequestValidation:
    """
    Property tests for OpenAI-compatible ChatCompletionRequest.
    
    **Validates: Requirements 1.2**
    """

    @given(
        model=valid_models,
        messages=valid_messages_list,
        provider=valid_providers,
        temperature=st.one_of(st.none(), st.floats(min_value=0, max_value=2)),
        max_tokens=st.one_of(st.none(), st.integers(min_value=1, max_value=4096)),
    )
    def test_valid_chat_completion_request_accepted(
        self, model, messages, provider, temperature, max_tokens
    ):
        """
        Property: Valid ChatCompletionRequest is accepted and converts to GenerateRequest.
        
        **Validates: Requirements 1.2**
        """
        request = ChatCompletionRequest(
            model=model,
            messages=messages,
            provider=provider,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        
        assert request.model == model
        assert request.messages == messages
        
        # Test conversion to GenerateRequest
        gen_request = request.to_generate_request()
        assert gen_request.model == model
        assert gen_request.messages == messages
        assert gen_request.provider == provider

    @given(messages=valid_messages_list)
    def test_chat_completion_requires_model(self, messages):
        """
        Property: ChatCompletionRequest without model is rejected.
        
        **Validates: Requirements 1.2**
        """
        with pytest.raises(ValidationError):
            ChatCompletionRequest(messages=messages)

    @given(model=valid_models)
    def test_chat_completion_requires_messages(self, model):
        """
        Property: ChatCompletionRequest without messages is rejected.
        
        **Validates: Requirements 1.2**
        """
        with pytest.raises(ValidationError):
            ChatCompletionRequest(model=model)
