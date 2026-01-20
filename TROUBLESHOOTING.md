# 故障排查指南

## 问题 1: 创建 Provider 凭据失败 (INTERNAL_ERROR)

### 错误信息
```json
{
  "error_code": "INTERNAL_ERROR",
  "error_message": "内部服务错误，请稍后重试"
}
```

### 原因
1. **ENCRYPTION_KEY 未配置** - 最常见的原因
2. **加密器未初始化** - 服务启动时没有初始化加密器
3. **服务使用旧代码** - 服务器运行的是没有加密器初始化的旧版本

### 解决方案

#### 方案 1: 使用启动脚本（推荐）
```bash
./start_server.sh
```
这会自动检查并创建配置文件。

#### 方案 2: 手动配置
```bash
# 1. 生成加密密钥
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# 2. 创建 .env 文件并添加密钥
echo "ENCRYPTION_KEY=<生成的密钥>" > .env

# 3. 重启服务
python -m app.main
```

#### 方案 3: 检查并修复
```bash
# 运行诊断脚本
./check_setup.sh

# 如果显示 ENCRYPTION_KEY 未配置，运行：
echo "ENCRYPTION_KEY=$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')" >> .env

# 重启服务（杀掉旧进程）
pkill -f "python.*app.main"
python -m app.main
```

---

## 问题 2: 认证失败 (Field required: authorization)

### 错误信息
```json
{
  "error_code": "INVALID_REQUEST",
  "error_message": "请求参数验证失败",
  "details": {
    "validation_errors": [{
      "field": "header.authorization",
      "message": "Field required"
    }]
  }
}
```

### 原因
API 使用 `Authorization` header 进行认证，而不是 `X-API-Key`。

### 解决方案

#### 正确的请求格式
```bash
# 方式 1: Bearer Token（推荐）
curl -X POST "http://localhost:8000/api/v1/generate" \
  -H "Authorization: Bearer <your-api-key>" \
  -H "Content-Type: application/json" \
  -d '{"provider": "onerouter", "model": "gpt-3.5-turbo", "prompt": "Hello"}'

# 方式 2: 直接传递 Token
curl -X POST "http://localhost:8000/api/v1/generate" \
  -H "Authorization: <your-api-key>" \
  -H "Content-Type: application/json" \
  -d '{"provider": "onerouter", "model": "gpt-3.5-turbo", "prompt": "Hello"}'
```

#### 错误的格式（不要使用）
```bash
# ❌ 错误：使用 X-API-Key
curl -H "X-API-Key: <your-api-key>" ...
```

---

## 问题 3: 生成接口返回 Provider 错误

### 错误信息
```json
{
  "status": "failed",
  "error": {
    "code": "INVALID_API_KEY",
    "message": "The token status is not available"
  }
}
```

### 原因
测试时使用的是假的 Provider API Key（`test-onerouter-key-12345`），真实的 Provider 会拒绝这个 Key。

### 解决方案

#### 方案 1: 使用真实的 Provider 凭据
```bash
# 1. 获取真实的 Provider API Key（从 OneRouter/Wavespeed/LibLib 官网）

# 2. 创建真实的 Provider 凭据
curl -X POST "http://localhost:8000/api/v1/admin/providers" \
  -H "Content-Type: application/json" \
  -d '{
    "provider": "onerouter",
    "name": "生产环境凭据",
    "credentials": {
      "api_key": "<真实的-API-Key>"
    }
  }'

# 3. 再次测试生成接口
```

#### 方案 2: 仅测试 Gateway 功能
如果只是测试 Gateway 本身的功能（认证、配额、用量统计等），不需要真实的 Provider Key。
错误响应也会被正确记录和统计。

---

## 问题 4: 服务启动失败 (ModuleNotFoundError: No module named 'app')

### 错误信息
```
ModuleNotFoundError: No module named 'app'
```

### 原因
Python 无法找到 `app` 模块，通常是因为：
1. 不在项目根目录运行
2. PYTHONPATH 未设置

### 解决方案

#### 方案 1: 使用模块方式运行（推荐）
```bash
# 在项目根目录运行
python -m app.main
```

#### 方案 2: 使用启动脚本
```bash
./start_server.sh
```

#### 方案 3: 设置 PYTHONPATH
```bash
export PYTHONPATH=$PWD
python app/main.py
```

---

## 问题 5: 端口被占用

### 错误信息
```
OSError: [Errno 48] Address already in use
```

### 解决方案

#### 查找并杀掉占用进程
```bash
# 查找占用 8000 端口的进程
lsof -i :8000

# 杀掉进程
kill <PID>

# 或者一键杀掉
pkill -f "python.*app.main"
```

#### 使用其他端口
修改 `app/main.py` 中的端口号：
```python
uvicorn.run(
    "app.main:app",
    host="0.0.0.0",
    port=8001,  # 改为其他端口
    reload=settings.debug,
)
```

---

## 完整的问题诊断流程

```bash
# 1. 运行诊断脚本
./check_setup.sh

# 2. 如果有问题，按提示修复

# 3. 停止旧服务
pkill -f "python.*app.main"

# 4. 启动新服务
./start_server.sh
# 或
python -m app.main

# 5. 测试服务
curl http://localhost:8000/health

# 6. 运行完整测试
./test_api.sh
```

---

## 常用命令

### 检查服务状态
```bash
# 健康检查
curl http://localhost:8000/health

# 查看进程
ps aux | grep "python.*app.main"

# 查看端口占用
lsof -i :8000
```

### 查看日志
```bash
# 如果使用 start_server.sh 启动，日志在终端输出

# 如果后台运行，重定向到文件
python -m app.main > server.log 2>&1 &

# 查看日志
tail -f server.log
```

### 数据库操作
```bash
# 查看 API Keys
sqlite3 llm_gateway.db "SELECT id, name, is_active FROM api_keys;"

# 查看 Provider 凭据
sqlite3 llm_gateway.db "SELECT id, provider, name, is_active FROM provider_credentials;"

# 查看用量记录
sqlite3 llm_gateway.db "SELECT * FROM usage_records ORDER BY created_at DESC LIMIT 10;"

# 清空数据库（重新开始）
rm llm_gateway.db
python -m app.main  # 会自动重建表
```

---

## 获取帮助

1. 运行 `./check_setup.sh` 诊断环境
2. 查看服务日志输出
3. 访问 http://localhost:8000/docs 查看 API 文档
4. 查看 [QUICK_START.md](QUICK_START.md) 快速开始指南
5. 查看 [API_TEST_GUIDE.md](API_TEST_GUIDE.md) 接口测试指南
