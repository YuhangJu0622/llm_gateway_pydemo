# Design Document: LLM API Gateway

## Overview

LLM API Gateway 是一个基于 Python 的中间层服务，采用 FastAPI 框架构建。系统通过适配器模式统一不同 LLM 提供商的 API 差异，提供统一的 RESTful 接口供团队内部网站调用。

### 核心设计原则

1. **适配器模式**: 每个 Provider 有独立的 Adapter，负责请求/响应格式转换
2. **异步优先**: 使用 asyncio 处理并发请求，支持同步和异步两种调用模式
3. **可扩展性**: 新增 Provider 只需实现 Adapter 接口
4. **安全性**: API Key 认证、凭据加密存储

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Client Apps                               │
│              (Website A, Website B, Website C)                   │
└─────────────────────────┬───────────────────────────────────────┘
                          │ HTTP/HTTPS (Unified API)
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                      LLM API Gateway                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐  │
│  │ Auth Layer   │  │ Rate Limiter │  │ Usage Tracker        │  │
│  │ (API Key)    │  │ (Quota)      │  │ (Statistics)         │  │
│  └──────┬───────┘  └──────┬───────┘  └──────────┬───────────┘  │
│         │                 │                      │              │
│         ▼                 ▼                      ▼              │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │                    Request Router                        │   │
│  └─────────────────────────┬───────────────────────────────┘   │
│                            │                                    │
│         ┌──────────────────┼──────────────────┐                │
│         ▼                  ▼                  ▼                │
│  ┌─────────────┐   ┌─────────────┐   ┌─────────────┐          │
│  │ OneRouter   │   │ Wavespeed   │   │ LibLib      │          │
│  │ Adapter     │   │ Adapter     │   │ Adapter     │          │
│  └──────┬──────┘   └──────┬──────┘   └──────┬──────┘          │
└─────────┼─────────────────┼─────────────────┼──────────────────┘
          │                 │                 │
          ▼                 ▼                 ▼
   ┌─────────────┐   ┌─────────────┐   ┌─────────────┐
   │ OneRouter   │   │ Wavespeed   │   │ LibLib      │
   │ API         │   │ API         │   │ API         │
   └─────────────┘   └─────────────┘   └─────────────┘
```


## Components and Interfaces

### 1. API Layer (FastAPI Routes)

```python
# 统一请求入口
POST /api/v1/generate          # 通用生成接口
POST /api/v1/chat/completions  # OpenAI 兼容接口
GET  /api/v1/tasks/{task_id}   # 异步任务状态查询

# 管理接口
POST   /api/v1/admin/api-keys           # 创建 API Key
GET    /api/v1/admin/api-keys           # 列出 API Keys
DELETE /api/v1/admin/api-keys/{key_id}  # 删除 API Key
PUT    /api/v1/admin/api-keys/{key_id}  # 更新 API Key

POST   /api/v1/admin/providers           # 添加 Provider 凭据
GET    /api/v1/admin/providers           # 列出 Providers
PUT    /api/v1/admin/providers/{id}      # 更新 Provider 凭据

GET    /api/v1/usage/stats               # 用量统计
GET    /api/v1/usage/quota               # 配额查询
```

### 2. Provider Adapter Interface

```python
from abc import ABC, abstractmethod
from typing import AsyncIterator, Optional
from pydantic import BaseModel

class GenerateRequest(BaseModel):
    """统一请求格式"""
    provider: str                    # 目标提供商
    model: str                       # 模型名称
    prompt: Optional[str] = None     # 文本提示
    messages: Optional[list] = None  # 对话消息 (OpenAI 格式)
    parameters: dict = {}            # 模型参数
    async_mode: bool = False         # 是否异步模式

class GenerateResponse(BaseModel):
    """统一响应格式"""
    request_id: str
    provider: str
    model: str
    status: str                      # "completed", "pending", "failed"
    content: Optional[str] = None    # 生成内容
    task_id: Optional[str] = None    # 异步任务 ID
    usage: Optional[dict] = None     # token 用量
    error: Optional[dict] = None     # 错误信息

class ProviderAdapter(ABC):
    """Provider 适配器基类"""
    
    @property
    @abstractmethod
    def provider_name(self) -> str:
        """返回提供商名称"""
        pass
    
    @abstractmethod
    async def generate(self, request: GenerateRequest, credential: dict) -> GenerateResponse:
        """执行生成请求"""
        pass
    
    @abstractmethod
    async def get_task_status(self, task_id: str, credential: dict) -> GenerateResponse:
        """查询异步任务状态"""
        pass
    
    def validate_request(self, request: GenerateRequest) -> bool:
        """验证请求参数"""
        return True
```


### 3. Provider Adapters Implementation

#### OneRouter Adapter
```python
class OneRouterAdapter(ProviderAdapter):
    """OneRouter 适配器 - OpenAI 兼容格式"""
    
    BASE_URL = "https://llm.onerouter.pro/v1"
    
    @property
    def provider_name(self) -> str:
        return "onerouter"
    
    async def generate(self, request: GenerateRequest, credential: dict) -> GenerateResponse:
        # 转换为 OpenAI chat completions 格式
        # POST /v1/chat/completions
        # Headers: Authorization: Bearer <API_KEY>
        pass
```

#### Wavespeed Adapter
```python
class WavespeedAdapter(ProviderAdapter):
    """Wavespeed 适配器 - 异步任务模式"""
    
    BASE_URL = "https://api.wavespeed.ai"
    
    @property
    def provider_name(self) -> str:
        return "wavespeed"
    
    async def generate(self, request: GenerateRequest, credential: dict) -> GenerateResponse:
        # 提交生成任务，返回 task_id
        # 需要轮询或回调获取结果
        pass
    
    async def get_task_status(self, task_id: str, credential: dict) -> GenerateResponse:
        # 查询任务状态和结果
        pass
```

#### LibLib Adapter
```python
class LibLibAdapter(ProviderAdapter):
    """LibLib 适配器 - AccessKey/SecretKey 认证"""
    
    BASE_URL = "https://www.liblib.art/api"
    
    @property
    def provider_name(self) -> str:
        return "liblib"
    
    async def generate(self, request: GenerateRequest, credential: dict) -> GenerateResponse:
        # 使用 AccessKey + SecretKey 签名
        # 提交生成任务，返回 generateUuid
        pass
    
    async def get_task_status(self, task_id: str, credential: dict) -> GenerateResponse:
        # 查询生成结果
        pass
```

### 4. Authentication & Authorization

```python
class AuthService:
    """认证服务"""
    
    async def validate_api_key(self, api_key: str) -> Optional[APIKeyInfo]:
        """验证 API Key，返回关联信息"""
        pass
    
    async def check_provider_access(self, api_key_info: APIKeyInfo, provider: str) -> bool:
        """检查 API Key 是否有权访问指定 Provider"""
        pass

class APIKeyInfo(BaseModel):
    key_id: str
    name: str
    allowed_providers: list[str]
    quota_limits: dict
    is_active: bool
    created_at: datetime
```


### 5. Usage Tracking & Quota Management

```python
class UsageTracker:
    """用量追踪器"""
    
    async def record_usage(self, usage_record: UsageRecord) -> None:
        """记录一次 API 调用"""
        pass
    
    async def get_usage_stats(
        self, 
        api_key_id: Optional[str] = None,
        provider: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ) -> UsageStats:
        """查询用量统计"""
        pass

class QuotaManager:
    """配额管理器"""
    
    async def check_quota(self, api_key_id: str) -> QuotaStatus:
        """检查配额状态"""
        pass
    
    async def consume_quota(self, api_key_id: str, tokens: int) -> bool:
        """消费配额，返回是否成功"""
        pass
    
    async def reset_quota(self, api_key_id: str, period: str) -> None:
        """重置配额 (daily/monthly)"""
        pass

class UsageRecord(BaseModel):
    api_key_id: str
    provider: str
    model: str
    request_id: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    response_time_ms: int
    status: str
    timestamp: datetime

class QuotaStatus(BaseModel):
    api_key_id: str
    daily_calls_used: int
    daily_calls_limit: int
    monthly_calls_used: int
    monthly_calls_limit: int
    daily_tokens_used: int
    daily_tokens_limit: int
    monthly_tokens_used: int
    monthly_tokens_limit: int
```

### 6. Request Router

```python
class RequestRouter:
    """请求路由器"""
    
    def __init__(self, adapters: dict[str, ProviderAdapter]):
        self.adapters = adapters
    
    async def route(self, request: GenerateRequest) -> ProviderAdapter:
        """根据请求选择适配器"""
        provider = request.provider
        if provider not in self.adapters:
            raise ProviderNotFoundError(f"Provider '{provider}' not supported")
        return self.adapters[provider]
    
    def get_available_providers(self) -> list[str]:
        """返回可用的提供商列表"""
        return list(self.adapters.keys())
```

## Data Models

### Database Schema (SQLite/PostgreSQL)

```sql
-- API Keys 表
CREATE TABLE api_keys (
    id VARCHAR(36) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    key_hash VARCHAR(64) NOT NULL UNIQUE,
    allowed_providers TEXT,  -- JSON array
    daily_call_limit INTEGER DEFAULT 1000,
    monthly_call_limit INTEGER DEFAULT 30000,
    daily_token_limit INTEGER DEFAULT 100000,
    monthly_token_limit INTEGER DEFAULT 3000000,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Provider 凭据表
CREATE TABLE provider_credentials (
    id VARCHAR(36) PRIMARY KEY,
    provider VARCHAR(50) NOT NULL,
    name VARCHAR(255) NOT NULL,
    credentials_encrypted TEXT NOT NULL,  -- 加密存储
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 用量记录表
CREATE TABLE usage_records (
    id VARCHAR(36) PRIMARY KEY,
    api_key_id VARCHAR(36) NOT NULL,
    provider VARCHAR(50) NOT NULL,
    model VARCHAR(100) NOT NULL,
    request_id VARCHAR(36) NOT NULL,
    prompt_tokens INTEGER DEFAULT 0,
    completion_tokens INTEGER DEFAULT 0,
    total_tokens INTEGER DEFAULT 0,
    response_time_ms INTEGER,
    status VARCHAR(20) NOT NULL,
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (api_key_id) REFERENCES api_keys(id)
);

-- 配额使用表 (按日/月聚合)
CREATE TABLE quota_usage (
    id VARCHAR(36) PRIMARY KEY,
    api_key_id VARCHAR(36) NOT NULL,
    period_type VARCHAR(10) NOT NULL,  -- 'daily' or 'monthly'
    period_start DATE NOT NULL,
    call_count INTEGER DEFAULT 0,
    token_count INTEGER DEFAULT 0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(api_key_id, period_type, period_start),
    FOREIGN KEY (api_key_id) REFERENCES api_keys(id)
);

CREATE INDEX idx_usage_records_api_key ON usage_records(api_key_id);
CREATE INDEX idx_usage_records_created_at ON usage_records(created_at);
CREATE INDEX idx_quota_usage_lookup ON quota_usage(api_key_id, period_type, period_start);
```


## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Request Format Validation
*For any* valid request containing provider, model, and prompt/messages fields, THE Gateway SHALL accept the request without format errors.
**Validates: Requirements 1.2**

### Property 2: Provider Routing Correctness
*For any* request specifying a valid provider name, THE Request_Router SHALL return the corresponding Provider_Adapter for that provider.
**Validates: Requirements 1.3, 7.1**

### Property 3: Request-Response Round Trip
*For any* valid GenerateRequest, converting to Provider-specific format and then converting the Provider response back to GenerateResponse SHALL preserve the semantic content (request_id, provider, model, content).
**Validates: Requirements 1.4, 1.5**

### Property 4: API Key CRUD Round Trip
*For any* valid API Key data, creating an API Key and then retrieving it SHALL return equivalent data (excluding the raw key which is hashed).
**Validates: Requirements 3.1**

### Property 5: API Key Authentication
*For any* API Key, validating it SHALL return true if and only if the key exists and is_active is true.
**Validates: Requirements 3.2, 3.3**

### Property 6: Provider Access Control
*For any* API Key and provider combination, access SHALL be granted if and only if the provider is in the API Key's allowed_providers list.
**Validates: Requirements 3.4, 3.5**

### Property 7: Credential Encryption Round Trip
*For any* Provider credential, encrypting and then decrypting SHALL produce the original credential value.
**Validates: Requirements 4.1, 4.5**

### Property 8: Multi-Credential Isolation
*For any* Provider with multiple credentials, each credential SHALL be independently retrievable and usable.
**Validates: Requirements 4.2**

### Property 9: Usage Record Completeness
*For any* completed request, the recorded UsageRecord SHALL contain all required fields: api_key_id, provider, model, request_id, token counts, response_time, status, timestamp.
**Validates: Requirements 5.1**

### Property 10: Usage Query Correctness
*For any* time range query, the returned usage records SHALL only include records with timestamps within the specified range.
**Validates: Requirements 5.2, 5.3, 5.4**

### Property 11: Usage Persistence Round Trip
*For any* UsageRecord, storing and then querying SHALL return the same record data.
**Validates: Requirements 5.5**

### Property 12: Quota Enforcement
*For any* API Key that has reached its quota limit (calls or tokens), subsequent requests SHALL be rejected with 429 status.
**Validates: Requirements 6.1, 6.2, 6.3**

### Property 13: Quota Query Accuracy
*For any* API Key, the reported quota usage SHALL equal the sum of actual usage records for the current period.
**Validates: Requirements 6.4**

### Property 14: Quota Reset Correctness
*For any* API Key, when a new billing period starts, the quota counters SHALL reset to zero.
**Validates: Requirements 6.5**

### Property 15: Default Provider Routing
*For any* request without explicit provider specification, WHERE a default provider is configured, THE Router SHALL use the default provider.
**Validates: Requirements 7.2**

### Property 16: Provider Unavailable Error
*For any* request targeting an unavailable provider, THE Gateway SHALL return 503 status with error details.
**Validates: Requirements 7.3**

### Property 17: Error Response Format
*For any* error from any Provider, the converted error response SHALL contain error_code, error_message, and request_id fields.
**Validates: Requirements 8.1, 8.2**

### Property 18: Invalid Request Rejection
*For any* request with invalid parameters, THE Gateway SHALL return 400 status with specific parameter error details.
**Validates: Requirements 8.3**

### Property 19: Internal Error Safety
*For any* internal error, the 500 response SHALL NOT contain stack traces, internal paths, or implementation details.
**Validates: Requirements 8.5**


## Error Handling

### Error Response Format

```python
class ErrorResponse(BaseModel):
    error_code: str           # 标准错误码
    error_message: str        # 用户友好的错误描述
    request_id: str           # 请求追踪 ID
    details: Optional[dict]   # 额外错误详情 (可选)

# 错误码定义
ERROR_CODES = {
    "INVALID_API_KEY": (401, "API Key 无效或已过期"),
    "FORBIDDEN_PROVIDER": (403, "无权访问该提供商"),
    "INVALID_REQUEST": (400, "请求参数无效"),
    "PROVIDER_NOT_FOUND": (404, "提供商不存在"),
    "QUOTA_EXCEEDED": (429, "配额已用尽"),
    "PROVIDER_ERROR": (502, "提供商返回错误"),
    "PROVIDER_UNAVAILABLE": (503, "提供商服务不可用"),
    "INTERNAL_ERROR": (500, "内部服务错误"),
}
```

### Error Handling Strategy

1. **认证错误 (401)**: API Key 无效、过期或缺失
2. **授权错误 (403)**: API Key 无权访问请求的 Provider
3. **请求错误 (400)**: 参数缺失、格式错误、值无效
4. **资源错误 (404)**: Provider 或资源不存在
5. **配额错误 (429)**: 调用次数或 token 超限
6. **上游错误 (502)**: Provider API 返回错误
7. **服务不可用 (503)**: Provider 服务暂时不可用
8. **内部错误 (500)**: 系统内部异常，不暴露细节

## Testing Strategy

### Unit Tests
- 测试各组件的独立功能
- 测试边界条件和错误处理
- 使用 pytest 框架

### Property-Based Tests
- 使用 Hypothesis 库进行属性测试
- 每个属性测试运行至少 100 次迭代
- 测试标注格式: `# Feature: llm-api-gateway, Property N: [property_text]`

### Integration Tests
- 使用 mock 服务测试 Provider 适配器
- 测试完整的请求-响应流程
- 测试数据库操作

### Test Configuration
```python
# pytest.ini
[pytest]
testpaths = tests
python_files = test_*.py
python_functions = test_*
addopts = -v --tb=short

# Hypothesis settings
hypothesis_profile = default
hypothesis_seed = 0
```

## Project Structure

```
llm-api-gateway/
├── app/
│   ├── __init__.py
│   ├── main.py                 # FastAPI 应用入口
│   ├── config.py               # 配置管理
│   ├── api/
│   │   ├── __init__.py
│   │   ├── routes/
│   │   │   ├── generate.py     # 生成接口
│   │   │   ├── admin.py        # 管理接口
│   │   │   └── usage.py        # 用量接口
│   │   └── dependencies.py     # 依赖注入
│   ├── adapters/
│   │   ├── __init__.py
│   │   ├── base.py             # 适配器基类
│   │   ├── onerouter.py        # OneRouter 适配器
│   │   ├── wavespeed.py        # Wavespeed 适配器
│   │   └── liblib.py           # LibLib 适配器
│   ├── services/
│   │   ├── __init__.py
│   │   ├── auth.py             # 认证服务
│   │   ├── router.py           # 请求路由
│   │   ├── usage.py            # 用量追踪
│   │   └── quota.py            # 配额管理
│   ├── models/
│   │   ├── __init__.py
│   │   ├── request.py          # 请求模型
│   │   ├── response.py         # 响应模型
│   │   └── database.py         # 数据库模型
│   └── utils/
│       ├── __init__.py
│       ├── crypto.py           # 加密工具
│       └── errors.py           # 错误处理
├── tests/
│   ├── __init__.py
│   ├── conftest.py             # pytest 配置
│   ├── test_adapters.py        # 适配器测试
│   ├── test_auth.py            # 认证测试
│   ├── test_router.py          # 路由测试
│   ├── test_usage.py           # 用量测试
│   ├── test_quota.py           # 配额测试
│   └── test_properties.py      # 属性测试
├── requirements.txt
├── pyproject.toml
└── README.md
```
