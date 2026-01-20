#!/bin/bash

# LLM API Gateway 接口时序测试脚本
# 使用 curl 按顺序测试所有接口

BASE_URL="http://localhost:8000"
API_KEY=""
PROVIDER_ID=""
API_KEY_ID=""

# 颜色定义
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# 打印步骤标题
print_step() {
    echo ""
    echo "============================================================"
    echo "步骤 $1: $2"
    echo "============================================================"
}

# 打印成功消息
print_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

# 打印警告消息
print_warning() {
    echo -e "${YELLOW}⚠️  $1${NC}"
}

# 打印错误消息
print_error() {
    echo -e "${RED}❌ $1${NC}"
}

# 检查服务是否运行
echo "============================================================"
echo "LLM API Gateway 接口测试"
echo "============================================================"
echo ""
echo "检查服务状态..."

if ! curl -s "$BASE_URL/health" > /dev/null 2>&1; then
    print_error "服务未运行！"
    echo ""
    echo "请先启动服务："
    echo "  ./start_server.sh"
    echo "或"
    echo "  python app/main.py"
    echo ""
    exit 1
fi

print_success "服务正在运行"
echo ""

# 步骤 1: 健康检查
print_step 1 "健康检查"
response=$(curl -s -w "\n%{http_code}" "$BASE_URL/health")
http_code=$(echo "$response" | tail -n1)
body=$(echo "$response" | sed '$d')

echo "响应: $body"
if [ "$http_code" = "200" ]; then
    print_success "健康检查通过"
else
    print_error "健康检查失败 (HTTP $http_code)"
    exit 1
fi

# 步骤 2: 创建 Provider 凭据
print_step 2 "创建 Provider 凭据"
response=$(curl -s -w "\n%{http_code}" -X POST "$BASE_URL/api/v1/admin/providers" \
    -H "Content-Type: application/json" \
    -d '{
        "provider": "onerouter",
        "name": "测试凭据 - OneRouter",
        "credentials": {
            "api_key": "test-onerouter-key-12345"
        }
    }')

http_code=$(echo "$response" | tail -n1)
body=$(echo "$response" | sed '$d')

echo "响应: $body"
if [ "$http_code" = "201" ]; then
    PROVIDER_ID=$(echo "$body" | grep -o '"id":"[^"]*"' | head -1 | cut -d'"' -f4)
    print_success "Provider 凭据创建成功，ID: $PROVIDER_ID"
else
    print_error "创建 Provider 凭据失败 (HTTP $http_code)"
fi

# 步骤 3: 列出所有 Provider 凭据
print_step 3 "列出所有 Provider 凭据"
response=$(curl -s -w "\n%{http_code}" "$BASE_URL/api/v1/admin/providers")
http_code=$(echo "$response" | tail -n1)
body=$(echo "$response" | sed '$d')

echo "响应: $body"
if [ "$http_code" = "200" ]; then
    print_success "Provider 凭据列表获取成功"
else
    print_error "获取 Provider 凭据列表失败 (HTTP $http_code)"
fi

# 步骤 4: 创建 API Key
print_step 4 "创建 API Key"
response=$(curl -s -w "\n%{http_code}" -X POST "$BASE_URL/api/v1/admin/api-keys" \
    -H "Content-Type: application/json" \
    -d '{
        "name": "测试 API Key",
        "allowed_providers": ["onerouter", "wavespeed"],
        "daily_call_limit": 1000,
        "monthly_call_limit": 30000,
        "daily_token_limit": 100000,
        "monthly_token_limit": 3000000
    }')

http_code=$(echo "$response" | tail -n1)
body=$(echo "$response" | sed '$d')

echo "响应: $body"
if [ "$http_code" = "201" ]; then
    API_KEY=$(echo "$body" | grep -o '"api_key":"[^"]*"' | cut -d'"' -f4)
    API_KEY_ID=$(echo "$body" | grep -o '"id":"[^"]*"' | head -1 | cut -d'"' -f4)
    print_success "API Key 创建成功"
    echo "   ID: $API_KEY_ID"
    echo "   Key: $API_KEY"
else
    print_error "创建 API Key 失败 (HTTP $http_code)"
    exit 1
fi

# 步骤 5: 列出所有 API Keys
print_step 5 "列出所有 API Keys"
response=$(curl -s -w "\n%{http_code}" "$BASE_URL/api/v1/admin/api-keys")
http_code=$(echo "$response" | tail -n1)
body=$(echo "$response" | sed '$d')

echo "响应: $body"
if [ "$http_code" = "200" ]; then
    print_success "API Keys 列表获取成功"
else
    print_error "获取 API Keys 列表失败 (HTTP $http_code)"
fi

# 步骤 6: 调用统一生成接口
print_step 6 "调用统一生成接口"
response=$(curl -s -w "\n%{http_code}" -X POST "$BASE_URL/api/v1/generate" \
    -H "Content-Type: application/json" \
    -H "Authorization: Bearer $API_KEY" \
    -d '{
        "provider": "onerouter",
        "model": "gpt-3.5-turbo",
        "prompt": "你好，请用一句话介绍人工智能。",
        "max_tokens": 50,
        "temperature": 0.7
    }')

http_code=$(echo "$response" | tail -n1)
body=$(echo "$response" | sed '$d')

echo "响应: $body"
if [ "$http_code" = "200" ]; then
    print_success "生成请求成功"
else
    print_warning "生成请求失败 (HTTP $http_code) - 可能是 Provider 凭据无效"
fi

# 步骤 7: 调用 OpenAI 兼容接口
print_step 7 "调用 OpenAI 兼容接口"
response=$(curl -s -w "\n%{http_code}" -X POST "$BASE_URL/api/v1/chat/completions" \
    -H "Content-Type: application/json" \
    -H "Authorization: Bearer $API_KEY" \
    -d '{
        "model": "gpt-3.5-turbo",
        "messages": [
            {"role": "system", "content": "你是一个有帮助的助手。"},
            {"role": "user", "content": "什么是机器学习？用一句话回答。"}
        ],
        "provider": "onerouter",
        "max_tokens": 50,
        "temperature": 0.8
    }')

http_code=$(echo "$response" | tail -n1)
body=$(echo "$response" | sed '$d')

echo "响应: $body"
if [ "$http_code" = "200" ]; then
    print_success "Chat Completions 请求成功"
else
    print_warning "Chat Completions 请求失败 (HTTP $http_code) - 可能是 Provider 凭据无效"
fi

# 步骤 8: 查询配额状态
print_step 8 "查询配额状态"
response=$(curl -s -w "\n%{http_code}" "$BASE_URL/api/v1/usage/quota" \
    -H "Authorization: Bearer $API_KEY")

http_code=$(echo "$response" | tail -n1)
body=$(echo "$response" | sed '$d')

echo "响应: $body"
if [ "$http_code" = "200" ]; then
    print_success "配额查询成功"
else
    print_error "配额查询失败 (HTTP $http_code)"
fi

# 步骤 9: 查询用量统计
print_step 9 "查询用量统计"
response=$(curl -s -w "\n%{http_code}" "$BASE_URL/api/v1/usage/stats" \
    -H "Authorization: Bearer $API_KEY")

http_code=$(echo "$response" | tail -n1)
body=$(echo "$response" | sed '$d')

echo "响应: $body"
if [ "$http_code" = "200" ]; then
    print_success "用量统计查询成功"
else
    print_error "用量统计查询失败 (HTTP $http_code)"
fi

# 步骤 10: 查询用量记录
print_step 10 "查询用量记录"
response=$(curl -s -w "\n%{http_code}" "$BASE_URL/api/v1/usage/records?limit=10&offset=0" \
    -H "Authorization: Bearer $API_KEY")

http_code=$(echo "$response" | tail -n1)
body=$(echo "$response" | sed '$d')

echo "响应: $body"
if [ "$http_code" = "200" ]; then
    print_success "用量记录查询成功"
else
    print_error "用量记录查询失败 (HTTP $http_code)"
fi

# 步骤 11: 更新 API Key
print_step 11 "更新 API Key"
response=$(curl -s -w "\n%{http_code}" -X PUT "$BASE_URL/api/v1/admin/api-keys/$API_KEY_ID" \
    -H "Content-Type: application/json" \
    -d '{
        "name": "更新后的测试 API Key",
        "daily_call_limit": 2000
    }')

http_code=$(echo "$response" | tail -n1)
body=$(echo "$response" | sed '$d')

echo "响应: $body"
if [ "$http_code" = "200" ]; then
    print_success "API Key 更新成功"
else
    print_error "API Key 更新失败 (HTTP $http_code)"
fi

# 步骤 12: 更新 Provider 凭据
if [ -n "$PROVIDER_ID" ]; then
    print_step 12 "更新 Provider 凭据"
    response=$(curl -s -w "\n%{http_code}" -X PUT "$BASE_URL/api/v1/admin/providers/$PROVIDER_ID" \
        -H "Content-Type: application/json" \
        -d '{
            "name": "更新后的测试凭据 - OneRouter"
        }')

    http_code=$(echo "$response" | tail -n1)
    body=$(echo "$response" | sed '$d')

    echo "响应: $body"
    if [ "$http_code" = "200" ]; then
        print_success "Provider 凭据更新成功"
    else
        print_error "Provider 凭据更新失败 (HTTP $http_code)"
    fi
fi

# 测试总结
echo ""
echo "============================================================"
echo "测试完成"
echo "============================================================"
print_success "所有基础接口测试完成"
echo ""
echo "注意事项："
echo "1. 生成接口可能失败，因为需要真实的 Provider API Key"
echo "2. 可以访问 http://localhost:8000/docs 查看完整 API 文档"
echo "3. 创建的测试数据保存在数据库中，可以手动清理"
echo ""
