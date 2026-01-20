#!/bin/bash

# LLM API Gateway 启动脚本
# 自动检查配置并启动服务

set -e

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo "============================================================"
echo "LLM API Gateway 启动脚本"
echo "============================================================"

# 检查 .env 文件
if [ ! -f .env ]; then
    echo -e "${YELLOW}⚠️  .env 文件不存在，正在创建...${NC}"
    
    # 生成加密密钥
    ENCRYPTION_KEY=$(python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
    
    # 创建 .env 文件
    cat > .env << EOF
# LLM API Gateway 配置
# 自动生成的配置文件

# 应用基础配置
APP_NAME=LLM API Gateway
APP_VERSION=0.1.0
DEBUG=true

# 数据库配置
DATABASE_URL=sqlite+aiosqlite:///./llm_gateway.db

# 加密配置 - 用于加密 Provider 凭据
ENCRYPTION_KEY=$ENCRYPTION_KEY

# Provider 配置
DEFAULT_PROVIDER=onerouter

# API 配置
API_PREFIX=/api/v1

# 配额默认值
DEFAULT_DAILY_CALL_LIMIT=1000
DEFAULT_MONTHLY_CALL_LIMIT=30000
DEFAULT_DAILY_TOKEN_LIMIT=100000
DEFAULT_MONTHLY_TOKEN_LIMIT=3000000
EOF
    
    echo -e "${GREEN}✅ .env 文件创建成功${NC}"
else
    echo -e "${GREEN}✅ .env 文件已存在${NC}"
    
    # 检查 ENCRYPTION_KEY 是否配置
    if ! grep -q "^ENCRYPTION_KEY=.\\+" .env; then
        echo -e "${YELLOW}⚠️  ENCRYPTION_KEY 未配置，正在添加...${NC}"
        ENCRYPTION_KEY=$(python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
        echo "ENCRYPTION_KEY=$ENCRYPTION_KEY" >> .env
        echo -e "${GREEN}✅ ENCRYPTION_KEY 已添加${NC}"
    fi
fi

# 检查依赖
echo ""
echo "检查依赖..."
if ! python -c "import fastapi" 2>/dev/null; then
    echo -e "${RED}❌ FastAPI 未安装${NC}"
    echo "请运行: pip install -r requirements.txt"
    exit 1
fi

if ! python -c "import cryptography" 2>/dev/null; then
    echo -e "${RED}❌ cryptography 未安装${NC}"
    echo "请运行: pip install -r requirements.txt"
    exit 1
fi

echo -e "${GREEN}✅ 依赖检查通过${NC}"

# 启动服务
echo ""
echo "============================================================"
echo "启动服务..."
echo "============================================================"
echo ""
echo "服务地址: http://localhost:8000"
echo "API 文档: http://localhost:8000/docs"
echo ""
echo "按 Ctrl+C 停止服务"
echo ""

python app/main.py
