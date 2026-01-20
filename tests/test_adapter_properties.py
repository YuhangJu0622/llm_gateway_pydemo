"""
Property-based tests for Provider Adapters.

**Property 3: Request-Response Round Trip**
*For any* valid GenerateRequest, converting to Provider-specific format and then
converting the Provider response back to GenerateResponse SHALL preserve the
semantic content (request_id, provider, model, content).

**Validates: Requirements 1.4, 1.5**
- 1.4: THE Provider_Adapter SHALL 将统一请求格式转换为 Provider 特定的 API 格式
- 1.5: THE Provider_Adapter SHALL 将 Provider 响应转换为统一的响应格式返回给 Client_App
"""

import pytest
from hypothesis import given, strategies as st, assume, settings

from app.models.request import GenerateRequest, Message
from app.models.response import GenerateResponse, UsageInfo
from app.adapters.onerouter import OneRouterAdapter
from app.adapters.wavespeed import WavespeedAdapter
from app.adapters.liblib import LibLibAdapter


# Strategies for generating valid data
valid_models = st.text(min_size=1, max_size=50).filter(lambda x: x.strip())
valid_prompts = st.text(min_size=1, max_size=500).filter(lambda x: x.strip())
valid_roles = st.sampled_from(["system", "user", "assistant"])
valid_message_content = st.text(min_size=1, max_size=200).filter(lambda x: x.strip())

valid_message = st.builds(
    Message,
    role=valid_roles,
    content=valid_message_content,
)

valid_messages_list = st.lists(valid_message, min_size=1, max_size=3)

valid_parameters = st.fixed_dictionaries({}, optional={
    "temperature": st.floats(min_value=0, max_value=2, allow_nan=False),
    "max_tokens": st.integers(min_value=1, max_value=4096),
    "top_p": st.floats(min_value=0, max_value=1, allow_nan=False),
})

# Strategy for generated content
valid_content = st.text(min_size=0, max_size=500)

# Strategy for usage info
valid_usage = st.builds(
    UsageInfo,
    prompt_tokens=st.integers(min_value=0, max_value=10000),
    completion_tokens=st.integers(min_value=0, max_value=10000),
    total_tokens=st.integers(min_value=0, max_value=20000),
)


class TestOneRouterRequestResponseRoundTrip:
    """
    Property 3: Request-Response Round Trip for OneRouter Adapter
    
    Tests that converting GenerateRequest to OpenAI format and parsing
    the response back preserves semantic content.
    
    **Validates: Requirements 1.4, 1.5**
    """

    @given(
        model=valid_models,
        prompt=valid_prompts,
        parameters=valid_parameters,
    )
    @settings(max_examples=100)
    def test_prompt_request_to_openai_format_preserves_content(
        self, model, prompt, parameters
    ):
        """
        Property: Converting prompt-based request to OpenAI format preserves model and prompt content.
        
        **Validates: Requirements 1.4**
        """
        adapter = OneRouterAdapter()
        request = GenerateRequest(
            provider="onerouter",
            model=model,
            prompt=prompt,
            parameters=parameters,
            async_mode=False,
        )
        
        openai_request = adapter._build_openai_request(request)
        
        # Model is preserved
        assert openai_request["model"] == model
        
        # Prompt is converted to user message
        assert len(openai_request["messages"]) == 1
        assert openai_request["messages"][0]["role"] == "user"
        assert openai_request["messages"][0]["content"] == prompt
        
        # Parameters are preserved
        for key, value in parameters.items():
            if key in openai_request:
                assert openai_request[key] == value

    @given(
        model=valid_models,
        messages=valid_messages_list,
        parameters=valid_parameters,
    )
    @settings(max_examples=100)
    def test_messages_request_to_openai_format_preserves_content(
        self, model, messages, parameters
    ):
        """
        Property: Converting messages-based request to OpenAI format preserves all messages.
        
        **Validates: Requirements 1.4**
        """
        adapter = OneRouterAdapter()
        request = GenerateRequest(
            provider="onerouter",
            model=model,
            messages=messages,
            parameters=parameters,
            async_mode=False,
        )
        
        openai_request = adapter._build_openai_request(request)
        
        # Model is preserved
        assert openai_request["model"] == model
        
        # All messages are preserved
        assert len(openai_request["messages"]) == len(messages)
        for i, msg in enumerate(messages):
            assert openai_request["messages"][i]["role"] == msg.role
            assert openai_request["messages"][i]["content"] == msg.content

    @given(
        request_id=st.uuids().map(str),
        model=valid_models,
        content=valid_content,
        usage=valid_usage,
    )
    @settings(max_examples=100)
    def test_openai_response_parsing_preserves_content(
        self, request_id, model, content, usage
    ):
        """
        Property: Parsing OpenAI response preserves content and usage info.
        
        **Validates: Requirements 1.5**
        """
        adapter = OneRouterAdapter()
        
        # Simulate OpenAI API response
        openai_response = {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": content,
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": usage.prompt_tokens,
                "completion_tokens": usage.completion_tokens,
                "total_tokens": usage.total_tokens,
            },
        }
        
        response = adapter._parse_success_response(
            request_id=request_id,
            model=model,
            response_data=openai_response,
        )
        
        # Semantic content is preserved
        assert response.request_id == request_id
        assert response.provider == "onerouter"
        assert response.model == model
        assert response.status == "completed"
        assert response.content == content
        
        # Usage info is preserved
        assert response.usage is not None
        assert response.usage.prompt_tokens == usage.prompt_tokens
        assert response.usage.completion_tokens == usage.completion_tokens
        assert response.usage.total_tokens == usage.total_tokens


class TestWavespeedRequestResponseRoundTrip:
    """
    Property 3: Request-Response Round Trip for Wavespeed Adapter
    
    Tests that converting GenerateRequest to Wavespeed format and parsing
    the response back preserves semantic content.
    
    **Validates: Requirements 1.4, 1.5**
    """

    @given(
        model=valid_models,
        prompt=valid_prompts,
        parameters=valid_parameters,
    )
    @settings(max_examples=100)
    def test_prompt_request_to_wavespeed_format_preserves_content(
        self, model, prompt, parameters
    ):
        """
        Property: Converting prompt-based request to Wavespeed format preserves model and prompt.
        
        **Validates: Requirements 1.4**
        """
        adapter = WavespeedAdapter()
        request = GenerateRequest(
            provider="wavespeed",
            model=model,
            prompt=prompt,
            parameters=parameters,
            async_mode=True,
        )
        
        wavespeed_request = adapter._build_wavespeed_request(request)
        
        # Model is preserved
        assert wavespeed_request["model"] == model
        
        # Prompt is preserved
        assert wavespeed_request["prompt"] == prompt
        
        # Parameters are preserved
        for key, value in parameters.items():
            if key in wavespeed_request:
                assert wavespeed_request[key] == value

    @given(
        model=valid_models,
        messages=valid_messages_list,
    )
    @settings(max_examples=100)
    def test_messages_request_to_wavespeed_format_converts_to_prompt(
        self, model, messages
    ):
        """
        Property: Converting messages-based request to Wavespeed format creates combined prompt.
        
        **Validates: Requirements 1.4**
        """
        adapter = WavespeedAdapter()
        request = GenerateRequest(
            provider="wavespeed",
            model=model,
            messages=messages,
            async_mode=True,
        )
        
        wavespeed_request = adapter._build_wavespeed_request(request)
        
        # Model is preserved
        assert wavespeed_request["model"] == model
        
        # Messages are converted to prompt - each message content should be present
        for msg in messages:
            assert msg.content in wavespeed_request["prompt"]

    @given(
        request_id=st.uuids().map(str),
        task_id=st.uuids().map(str),
        model=valid_models,
        content=valid_content,
    )
    @settings(max_examples=100)
    def test_wavespeed_completed_response_parsing_preserves_content(
        self, request_id, task_id, model, content
    ):
        """
        Property: Parsing completed Wavespeed task response preserves content.
        
        **Validates: Requirements 1.5**
        """
        adapter = WavespeedAdapter()
        
        # Simulate Wavespeed completed task response
        wavespeed_response = {
            "status": "completed",
            "model": model,
            "output": content,
        }
        
        response = adapter._parse_task_response(
            request_id=request_id,
            task_id=task_id,
            response_data=wavespeed_response,
        )
        
        # Semantic content is preserved
        assert response.request_id == request_id
        assert response.provider == "wavespeed"
        assert response.model == model
        assert response.status == "completed"
        assert response.content == content

    @given(
        request_id=st.uuids().map(str),
        task_id=st.uuids().map(str),
        model=valid_models,
    )
    @settings(max_examples=100)
    def test_wavespeed_pending_response_preserves_task_id(
        self, request_id, task_id, model
    ):
        """
        Property: Parsing pending Wavespeed task response preserves task_id.
        
        **Validates: Requirements 1.5**
        """
        adapter = WavespeedAdapter()
        
        # Simulate Wavespeed pending task response
        wavespeed_response = {
            "status": "processing",
            "model": model,
        }
        
        response = adapter._parse_task_response(
            request_id=request_id,
            task_id=task_id,
            response_data=wavespeed_response,
        )
        
        # Task ID is preserved for pending status
        assert response.request_id == request_id
        assert response.provider == "wavespeed"
        assert response.status == "pending"
        assert response.task_id == task_id


class TestLibLibRequestResponseRoundTrip:
    """
    Property 3: Request-Response Round Trip for LibLib Adapter
    
    Tests that converting GenerateRequest to LibLib format and parsing
    the response back preserves semantic content.
    
    **Validates: Requirements 1.4, 1.5**
    """

    @given(
        model=valid_models,
        prompt=valid_prompts,
        parameters=valid_parameters,
    )
    @settings(max_examples=100)
    def test_prompt_request_to_liblib_format_preserves_content(
        self, model, prompt, parameters
    ):
        """
        Property: Converting prompt-based request to LibLib format preserves model and prompt.
        
        **Validates: Requirements 1.4**
        """
        adapter = LibLibAdapter()
        request = GenerateRequest(
            provider="liblib",
            model=model,
            prompt=prompt,
            parameters=parameters,
            async_mode=True,
        )
        
        liblib_request = adapter._build_liblib_request(request)
        
        # Model is preserved
        assert liblib_request["model"] == model
        
        # Prompt is preserved
        assert liblib_request["prompt"] == prompt
        
        # Parameters are preserved
        for key, value in parameters.items():
            if key in liblib_request:
                assert liblib_request[key] == value

    @given(
        model=valid_models,
        messages=valid_messages_list,
    )
    @settings(max_examples=100)
    def test_messages_request_to_liblib_format_converts_to_prompt(
        self, model, messages
    ):
        """
        Property: Converting messages-based request to LibLib format creates combined prompt.
        
        **Validates: Requirements 1.4**
        """
        adapter = LibLibAdapter()
        request = GenerateRequest(
            provider="liblib",
            model=model,
            messages=messages,
            async_mode=True,
        )
        
        liblib_request = adapter._build_liblib_request(request)
        
        # Model is preserved
        assert liblib_request["model"] == model
        
        # Messages are converted to prompt - each message content should be present
        for msg in messages:
            assert msg.content in liblib_request["prompt"]

    @given(
        request_id=st.uuids().map(str),
        task_id=st.uuids().map(str),
        model=valid_models,
        content=valid_content,
    )
    @settings(max_examples=100)
    def test_liblib_completed_response_parsing_preserves_content(
        self, request_id, task_id, model, content
    ):
        """
        Property: Parsing completed LibLib task response preserves content.
        
        **Validates: Requirements 1.5**
        """
        adapter = LibLibAdapter()
        
        # Simulate LibLib completed task response
        liblib_response = {
            "data": {
                "status": "completed",
                "model": model,
                "output": content,
            }
        }
        
        response = adapter._parse_task_response(
            request_id=request_id,
            task_id=task_id,
            response_data=liblib_response,
        )
        
        # Semantic content is preserved
        assert response.request_id == request_id
        assert response.provider == "liblib"
        assert response.model == model
        assert response.status == "completed"
        assert response.content == content

    @given(
        request_id=st.uuids().map(str),
        task_id=st.uuids().map(str),
        model=valid_models,
    )
    @settings(max_examples=100)
    def test_liblib_pending_response_preserves_task_id(
        self, request_id, task_id, model
    ):
        """
        Property: Parsing pending LibLib task response preserves task_id.
        
        **Validates: Requirements 1.5**
        """
        adapter = LibLibAdapter()
        
        # Simulate LibLib pending task response
        liblib_response = {
            "data": {
                "status": "processing",
                "model": model,
            }
        }
        
        response = adapter._parse_task_response(
            request_id=request_id,
            task_id=task_id,
            response_data=liblib_response,
        )
        
        # Task ID is preserved for pending status
        assert response.request_id == request_id
        assert response.provider == "liblib"
        assert response.status == "pending"
        assert response.task_id == task_id


class TestSignatureGeneration:
    """
    Additional property tests for LibLib signature generation.
    
    **Validates: Requirements 1.4**
    """

    @given(
        method=st.sampled_from(["GET", "POST"]),
        path=st.text(min_size=1, max_size=100).map(lambda x: f"/api/{x}"),
        timestamp=st.integers(min_value=1000000000000, max_value=9999999999999).map(str),
        access_key=st.text(min_size=10, max_size=50).filter(lambda x: x.strip()),
        secret_key=st.text(min_size=10, max_size=50).filter(lambda x: x.strip()),
    )
    @settings(max_examples=100)
    def test_signature_is_deterministic(
        self, method, path, timestamp, access_key, secret_key
    ):
        """
        Property: Same inputs always produce the same signature.
        
        **Validates: Requirements 1.4**
        """
        adapter = LibLibAdapter()
        
        sig1 = adapter._generate_signature(method, path, timestamp, access_key, secret_key)
        sig2 = adapter._generate_signature(method, path, timestamp, access_key, secret_key)
        
        assert sig1 == sig2
        assert len(sig1) == 64  # SHA256 hex digest is 64 characters

    @given(
        method=st.sampled_from(["GET", "POST"]),
        path=st.text(min_size=1, max_size=100).map(lambda x: f"/api/{x}"),
        timestamp=st.integers(min_value=1000000000000, max_value=9999999999999).map(str),
        access_key=st.text(min_size=10, max_size=50).filter(lambda x: x.strip()),
        secret_key1=st.text(min_size=10, max_size=50).filter(lambda x: x.strip()),
        secret_key2=st.text(min_size=10, max_size=50).filter(lambda x: x.strip()),
    )
    @settings(max_examples=100)
    def test_different_secrets_produce_different_signatures(
        self, method, path, timestamp, access_key, secret_key1, secret_key2
    ):
        """
        Property: Different secret keys produce different signatures.
        
        **Validates: Requirements 1.4**
        """
        assume(secret_key1 != secret_key2)
        
        adapter = LibLibAdapter()
        
        sig1 = adapter._generate_signature(method, path, timestamp, access_key, secret_key1)
        sig2 = adapter._generate_signature(method, path, timestamp, access_key, secret_key2)
        
        assert sig1 != sig2
