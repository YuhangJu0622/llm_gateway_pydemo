#!/bin/bash

# LLM API Gateway 环境检查脚本
# 检查所有必需的配置和依赖

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

print_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠️  $1${NC}"
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
}

echo "============================================================"
echo "LLM API Gateway 环境检查"
echo "============================================================"
echo ""

# 检查 Python 版本
echo "1. 检查 Python 版本..."
if command -v python &> /dev/null; then
    PYTHON_VERSION=$(python --version 2>&1)
    echo "   $PYTHON_VERSION"
    print_success "Python 已安装"
else
    print_error "Python 未安装"
fi
echo ""

# 检查依赖包
echo "2. 检查依赖包..."
MISSING_DEPS=()

if python -c "import fastapi" 2>/dev/null; then
    print_success "fastapi 已安装"
else
    print_error "fastapi 未安装"
    MISSING_DEPS+=("fastapi")
fi

if python -c "import sqlalchemy" 2>/dev/null; then
    print_success "sqlalchemy 已安装"
else
    print_error "sqlalchemy 未安装"
    MISSING_DEPS+=("sqlalchemy")
fi

if python -c "import cryptography" 2>/dev/null; then
    print_success "cryptography 已安装"
else
    print_error "cryptography 未安装"
    MISSING_DEPS+=("cryptography")
fi

if python -c "import pydantic" 2>/dev/null; then
    print_success "pydantic 已安装"
else
    print_error "pydantic 未安装"
    MISSING_DEPS+=("pydantic")
fi

if [ ${#MISSING_DEPS[@]} -gt 0 ]; then
    echo ""
    print_warning "缺少依赖包，请运行: pip install -r requirements.txt"
fi
echo ""

# 检查 .env 文件
echo "3. 检查 .env 配置文件..."
if [ -f .env ]; then
    print_success ".env 文件存在"
    
    # 检查 ENCRYPTION_KEY
    if grep -q "^ENCRYPTION_KEY=.\\+" .env; then
        print_success "ENCRYPTION_KEY 已配置"
    else
        print_error "ENCRYPTION_KEY 未配置或为空"
        echo "   生成密钥: python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
    fi
    
    # 检查 DATABASE_URL
    if grep -q "^DATABASE_URL=" .env; then
        print_success "DATABASE_URL 已配置"
    else
        print_warning "DATABASE_URL 未配置（将使用默认值）"
    fi
else
    print_error ".env 文件不存在"
    echo "   请复制 .env.example 为 .env 并配置"
    echo "   或运行: ./start_server.sh 自动创建"
fi
echo ""

# 检查数据库文件
echo "4. 检查数据库..."
if [ -f llm_gateway.db ]; then
    print_success "数据库文件存在"
    DB_SIZE=$(ls -lh llm_gateway.db | awk '{print $5}')
    echo "   大小: $DB_SIZE"
else
    print_warning "数据库文件不存在（首次启动时会自动创建）"
fi
echo ""

# 检查服务状态
echo "5. 检查服务状态..."
if curl -s http://localhost:8000/health > /dev/null 2>&1; then
    print_success "服务正在运行"
    RESPONSE=$(curl -s http://localhost:8000/health)
    echo "   响应: $RESPONSE"
else
    print_warning "服务未运行"
    echo "   启动服务: ./start_server.sh 或 python app/main.py"
fi
echo ""

# 总结
echo "============================================================"
echo "检查总结"
echo "============================================================"

if [ ${#MISSING_DEPS[@]} -eq 0 ] && [ -f .env ] && grep -q "^ENCRYPTION_KEY=.\\+" .env; then
    print_success "环境配置完整，可以启动服务"
    echo ""
    echo "启动服务:"
    echo "  ./start_server.sh"
    echo ""
    echo "运行测试:"
    echo "  ./test_api.sh"
else
    print_warning "环境配置不完整，请按照上述提示修复"
    echo ""
    echo "快速修复:"
    echo "  1. 安装依赖: pip install -r requirements.txt"
    echo "  2. 启动服务: ./start_server.sh (会自动创建配置)"
fi
echo ""
