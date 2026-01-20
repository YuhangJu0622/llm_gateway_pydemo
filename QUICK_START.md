# 快速开始指南

## 问题诊断

如果遇到 `INTERNAL_ERROR` 错误，通常是因为缺少必需的配置。

### 常见错误

#### 错误 1: 创建 Provider 凭据失败
```json
{
  "error_code": "INTERNAL_ERROR",
  "error_message": "内部服务错误，请稍后重试"
}
```

**原因**: `ENCRYPTION_KEY` 未配置

**解决方案**: 按照下面的步骤配置环境

---

## 一键启动（推荐）

### 方法 1: 使用启动脚本（自动配置）

```bash
# 自动检查配置并启动服务
./start_server.sh
```

这个脚本会：
- ✅ 自动创建 `.env` 文件（如果不存在）
- ✅ 自动生成 `ENCRYPTION_KEY`
- ✅ 检查依赖
- ✅ 启动服务

### 方法 2: 手动配置

#### 步骤 1: 检查环境

```bash
./check_setup.sh
```

这会检查：
- Python 版本
- 依赖包
- 配置文件
- 数据库
- 服务状态

#### 步骤 2: 安装依赖

```bash
pip install -r requirements.txt
```

#### 步骤 3: 配置环境变量

```bash
# 复制配置文件
cp .env.example .env

# 生成加密密钥
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# 将生成的密钥填入 .env 文件的 ENCRYPTION_KEY
```

或者直接运行：

```bash
# 自动生成并添加到 .env
echo "ENCRYPTION_KEY=$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')" >> .env
```

#### 步骤 4: 启动服务

```bash
python app/main.py
```

---

## 测试接口

### 方法 1: 使用自动化测试脚本

```bash
# Shell 脚本（推荐）
./test_api.sh

# 或 Python 脚本
python test_api_sequence.py
```

### 方法 2: 使用 Swagger UI

访问 http://localhost:8000/docs

### 方法 3: 手动测试

```bash
# 1. 健康检查
curl http://localhost:8000/health

# 2. 创建 Provider 凭据
curl -X POST "http://localhost:8000/api/v1/admin/providers" \
  -H "Content-Type: application/json" \
  -d '{
    "provider": "onerouter",
    "name": "测试凭据",
    "credentials": {"api_key": "test-key"}
  }'

# 3. 创建 API Key
curl -X POST "http://localhost:8000/api/v1/admin/api-keys" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "测试 Key",
    "daily_call_limit": 1000
  }'
```

---

## 完整工作流程

```
┌─────────────────────────────────────────────────────────┐
│ 1. 环境检查                                              │
│    ./check_setup.sh                                     │
└─────────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────────┐
│ 2. 启动服务                                              │
│    ./start_server.sh                                    │
│    或 python app/main.py                                │
└─────────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────────┐
│ 3. 测试接口                                              │
│    ./test_api.sh                                        │
│    或访问 http://localhost:8000/docs                    │
└─────────────────────────────────────────────────────────┘
```

---

## 故障排查

### 问题 1: 服务启动失败

**检查日志**:
```bash
python app/main.py
```

常见错误：
- `ENCRYPTION_KEY is not configured` → 配置 `.env` 文件
- `Failed to initialize database` → 检查数据库文件权限
- `Address already in use` → 端口 8000 被占用，修改端口或关闭占用进程

### 问题 2: 测试脚本失败

**检查服务状态**:
```bash
curl http://localhost:8000/health
```

如果返回 `Connection refused`，说明服务未启动。

### 问题 3: 创建 Provider 凭据失败

**检查 ENCRYPTION_KEY**:
```bash
grep ENCRYPTION_KEY .env
```

应该看到类似：
```
ENCRYPTION_KEY=xMMENTOwbFxZAMZrCn--qyBh2TwE2Jn7GfuiusqH_5o=
```

如果为空或不存在，重新生成：
```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

---

## 配置文件说明

### .env 文件结构

```bash
# 必需配置
ENCRYPTION_KEY=<生成的密钥>          # 必须配置！
DATABASE_URL=sqlite+aiosqlite:///./llm_gateway.db

# 可选配置
DEBUG=true                           # 开发模式
DEFAULT_PROVIDER=onerouter           # 默认 Provider
DEFAULT_DAILY_CALL_LIMIT=1000        # 默认配额
```

### 最小配置

只需要配置 `ENCRYPTION_KEY`，其他都有默认值：

```bash
ENCRYPTION_KEY=xMMENTOwbFxZAMZrCn--qyBh2TwE2Jn7GfuiusqH_5o=
```

---

## 有用的命令

```bash
# 环境检查
./check_setup.sh

# 启动服务
./start_server.sh

# 测试接口
./test_api.sh

# 查看 API 文档
open http://localhost:8000/docs

# 查看数据库
sqlite3 llm_gateway.db "SELECT * FROM api_keys;"

# 清理数据库（重新开始）
rm llm_gateway.db
python app/main.py  # 会自动重建
```

---

## 下一步

1. ✅ 启动服务
2. ✅ 运行测试
3. 📖 阅读 [API_TEST_GUIDE.md](API_TEST_GUIDE.md) 了解详细的接口说明
4. 📊 查看 [API_SEQUENCE_DIAGRAM.md](API_SEQUENCE_DIAGRAM.md) 了解调用时序
5. 🔧 配置真实的 Provider 凭据开始使用

---

## 获取帮助

- 查看日志输出
- 运行 `./check_setup.sh` 诊断问题
- 查看 [README.md](README.md) 了解项目详情
- 访问 http://localhost:8000/docs 查看 API 文档
