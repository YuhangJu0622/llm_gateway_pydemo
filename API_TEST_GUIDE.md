# LLM API Gateway 接口测试指南

## 测试时序图

```
┌─────────────┐
│ 1. 初始化   │
└─────────────┘
      │
      ├─→ POST /api/v1/admin/providers (创建 Provider 凭据)
      │
      └─→ POST /api/v1/admin/api-keys (创建 API Key)
      
┌─────────────┐
│ 2. 核心功能 │
└─────────────┘
      │
      ├─→ POST /api/v1/generate (统一生成接口)
      │
      ├─→ POST /api/v1/chat/completions (OpenAI 兼容接口)
      │
      └─→ GET /api/v1/tasks/{task_id} (查询异步任务)
      
┌─────────────┐
│ 3. 监控查询 │
└─────────────┘
      │
      ├─→ GET /api/v1/usage/quota (查询配额状态)
      │
      ├─→ GET /api/v1/usage/stats (查询用量统计)
      │
      └─→ GET /api/v1/usage/records (查询用量记录)
      
┌─────────────┐
│ 4. 管理维护 │
└─────────────┘
      │
      ├─→ GET /api/v1/admin/api-keys (列出 API Keys)
      │
      ├─→ PUT /api/v1/admin/api-keys/{key_id} (更新 API Key)
      │
      ├─→ GET /api/v1/admin/providers (列出 Provider 凭据)
      │
      └─→ PUT /api/v1/admin/providers/{id} (更新 Provider 凭据)
```

## 详细测试步骤

### 步骤 1: 启动服务

```bash
# 确保已安装依赖
pip install -r requirements.txt

# 配置环境变量（创建 .env 文件）
cp .env.example .env

# 启动服务
python app/main.py
```

服务将在 `http://localhost:8000` 启动

### 步骤 2: 创建 Provider 凭据

**接口**: `POST /api/v1/admin/providers`

```bash
curl -X POST "http://localhost:8000/api/v1/admin/providers" \
  -H "Content-Type: application/json" \
  -d '{
    "provider": "onerouter",
    "name": "OneRouter 测试凭据",
    "credentials": {
      "api_key": "your-onerouter-api-key"
    }
  }'
```

**响应示例**:
```json
{
  "id": "cred-123456",
  "provider": "onerouter",
  "name": "OneRouter 测试凭据",
  "is_active": true,
  "created_at": "2026-01-20T10:00:00",
  "updated_at": "2026-01-20T10:00:00"
}
```

### 步骤 3: 创建 API Key

**接口**: `POST /api/v1/admin/api-keys`

```bash
curl -X POST "http://localhost:8000/api/v1/admin/api-keys" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "测试 API Key",
    "allowed_providers": ["onerouter", "wavespeed"],
    "daily_call_limit": 1000,
    "monthly_call_limit": 30000,
    "daily_token_limit": 100000,
    "monthly_token_limit": 3000000
  }'
```

**响应示例**:
```json
{
  "id": "key-123456",
  "name": "测试 API Key",
  "api_key": "sk-abc123def456...",
  "allowed_providers": ["onerouter", "wavespeed"],
  "daily_call_limit": 1000,
  "monthly_call_limit": 30000,
  "daily_token_limit": 100000,
  "monthly_token_limit": 3000000,
  "is_active": true,
  "created_at": "2026-01-20T10:01:00",
  "updated_at": "2026-01-20T10:01:00"
}
```

⚠️ **重要**: 保存返回的 `api_key`，后续请求需要使用！

### 步骤 4: 调用生成接口

**接口**: `POST /api/v1/generate`

```bash
curl -X POST "http://localhost:8000/api/v1/generate" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: sk-abc123def456..." \
  -d '{
    "provider": "onerouter",
    "model": "gpt-3.5-turbo",
    "prompt": "你好，请介绍一下人工智能。",
    "max_tokens": 100,
    "temperature": 0.7
  }'
```

**响应示例**:
```json
{
  "request_id": "req-789012",
  "status": "completed",
  "text": "人工智能（AI）是计算机科学的一个分支...",
  "usage": {
    "prompt_tokens": 15,
    "completion_tokens": 85,
    "total_tokens": 100
  },
  "provider": "onerouter",
  "model": "gpt-3.5-turbo"
}
```

### 步骤 5: 调用 OpenAI 兼容接口

**接口**: `POST /api/v1/chat/completions`

```bash
curl -X POST "http://localhost:8000/api/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: sk-abc123def456..." \
  -d '{
    "model": "gpt-3.5-turbo",
    "messages": [
      {"role": "system", "content": "你是一个有帮助的助手。"},
      {"role": "user", "content": "什么是机器学习？"}
    ],
    "provider": "onerouter",
    "max_tokens": 150,
    "temperature": 0.8
  }'
```

**响应示例**:
```json
{
  "id": "chatcmpl-123",
  "object": "chat.completion",
  "created": 1705747200,
  "model": "gpt-3.5-turbo",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "机器学习是人工智能的一个子领域..."
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 25,
    "completion_tokens": 120,
    "total_tokens": 145
  }
}
```

### 步骤 6: 查询异步任务状态

**接口**: `GET /api/v1/tasks/{task_id}`

```bash
curl -X GET "http://localhost:8000/api/v1/tasks/req-789012" \
  -H "X-API-Key: sk-abc123def456..."
```

### 步骤 7: 查询配额状态

**接口**: `GET /api/v1/usage/quota`

```bash
curl -X GET "http://localhost:8000/api/v1/usage/quota" \
  -H "X-API-Key: sk-abc123def456..."
```

**响应示例**:
```json
{
  "api_key_id": "key-123456",
  "daily_calls_used": 2,
  "daily_calls_limit": 1000,
  "daily_calls_remaining": 998,
  "monthly_calls_used": 2,
  "monthly_calls_limit": 30000,
  "monthly_calls_remaining": 29998,
  "daily_tokens_used": 245,
  "daily_tokens_limit": 100000,
  "daily_tokens_remaining": 99755,
  "monthly_tokens_used": 245,
  "monthly_tokens_limit": 3000000,
  "monthly_tokens_remaining": 2999755
}
```

### 步骤 8: 查询用量统计

**接口**: `GET /api/v1/usage/stats`

```bash
# 查询所有用量
curl -X GET "http://localhost:8000/api/v1/usage/stats" \
  -H "X-API-Key: sk-abc123def456..."

# 按 Provider 过滤
curl -X GET "http://localhost:8000/api/v1/usage/stats?provider=onerouter" \
  -H "X-API-Key: sk-abc123def456..."

# 按时间范围查询
curl -X GET "http://localhost:8000/api/v1/usage/stats?start_time=2026-01-20T00:00:00&end_time=2026-01-20T23:59:59" \
  -H "X-API-Key: sk-abc123def456..."
```

**响应示例**:
```json
{
  "total_calls": 2,
  "successful_calls": 2,
  "failed_calls": 0,
  "total_prompt_tokens": 40,
  "total_completion_tokens": 205,
  "total_tokens": 245,
  "avg_response_time_ms": 1250.5
}
```

### 步骤 9: 查询用量记录

**接口**: `GET /api/v1/usage/records`

```bash
curl -X GET "http://localhost:8000/api/v1/usage/records?limit=10&offset=0" \
  -H "X-API-Key: sk-abc123def456..."
```

**响应示例**:
```json
[
  {
    "id": "record-001",
    "api_key_id": "key-123456",
    "provider": "onerouter",
    "model": "gpt-3.5-turbo",
    "request_id": "req-789012",
    "prompt_tokens": 15,
    "completion_tokens": 85,
    "total_tokens": 100,
    "response_time_ms": 1200,
    "status": "completed",
    "error_message": null,
    "created_at": "2026-01-20T10:05:00"
  }
]
```

### 步骤 10: 管理接口测试

#### 列出所有 API Keys
```bash
curl -X GET "http://localhost:8000/api/v1/admin/api-keys" \
  -H "Content-Type: application/json"
```

#### 更新 API Key
```bash
curl -X PUT "http://localhost:8000/api/v1/admin/api-keys/key-123456" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "更新后的 API Key",
    "daily_call_limit": 2000
  }'
```

#### 列出所有 Provider 凭据
```bash
curl -X GET "http://localhost:8000/api/v1/admin/providers" \
  -H "Content-Type: application/json"
```

#### 更新 Provider 凭据
```bash
curl -X PUT "http://localhost:8000/api/v1/admin/providers/cred-123456" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "更新后的凭据名称",
    "is_active": true
  }'
```

### 步骤 11: 健康检查

**接口**: `GET /health`

```bash
curl -X GET "http://localhost:8000/health"
```

**响应示例**:
```json
{
  "status": "healthy",
  "service": "LLM API Gateway",
  "version": "1.0.0"
}
```

## 测试注意事项

1. **环境配置**: 确保 `.env` 文件中配置了正确的 `ENCRYPTION_KEY`
2. **Provider 凭据**: 需要先配置有效的 Provider 凭据才能调用生成接口
3. **API Key 认证**: 所有生成和用量接口都需要在请求头中携带 `X-API-Key`
4. **配额限制**: 注意配额限制，超出限制会返回 429 错误
5. **错误处理**: 所有错误响应都包含 `error_code`、`error_message` 和 `request_id`

## API 文档

启动服务后，可以访问自动生成的 API 文档：

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- OpenAPI Schema: http://localhost:8000/openapi.json
