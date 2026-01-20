"""
数据库模型定义 - SQLAlchemy ORM 模型

Requirements:
- 3.1: API Key 管理 (创建、查看、禁用)
- 4.1: Provider 凭据安全存储
- 5.5: 用量数据持久化存储
"""

import uuid
from datetime import datetime, date

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    """SQLAlchemy 声明式基类"""
    pass


def generate_uuid() -> str:
    """生成 UUID 字符串"""
    return str(uuid.uuid4())


class APIKey(Base):
    """
    API Keys 表 - 存储客户端应用的访问密钥
    
    Requirements: 3.1 - THE Gateway SHALL 支持创建、查看、禁用 API_Key
    """
    __tablename__ = "api_keys"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(255), nullable=False, comment="API Key 名称/描述")
    key_hash = Column(String(64), nullable=False, unique=True, comment="API Key 哈希值")
    allowed_providers = Column(Text, nullable=True, comment="允许访问的 Provider 列表 (JSON)")
    
    # 配额限制
    daily_call_limit = Column(Integer, default=1000, comment="每日调用次数限制")
    monthly_call_limit = Column(Integer, default=30000, comment="每月调用次数限制")
    daily_token_limit = Column(Integer, default=100000, comment="每日 token 限制")
    monthly_token_limit = Column(Integer, default=3000000, comment="每月 token 限制")
    
    # 状态
    is_active = Column(Boolean, default=True, comment="是否启用")
    
    # 时间戳
    created_at = Column(DateTime, default=datetime.utcnow, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment="更新时间")

    # 关系
    usage_records = relationship("UsageRecord", back_populates="api_key", cascade="all, delete-orphan")
    quota_usages = relationship("QuotaUsage", back_populates="api_key", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<APIKey(id={self.id}, name={self.name}, is_active={self.is_active})>"


class ProviderCredential(Base):
    """
    Provider 凭据表 - 存储各 Provider 的认证凭据
    
    Requirements: 4.1 - THE Gateway SHALL 支持安全存储各 Provider 的 Provider_Credential
    """
    __tablename__ = "provider_credentials"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    provider = Column(String(50), nullable=False, comment="Provider 名称")
    name = Column(String(255), nullable=False, comment="凭据名称/描述")
    credentials_encrypted = Column(Text, nullable=False, comment="加密后的凭据 (JSON)")
    
    # 状态
    is_active = Column(Boolean, default=True, comment="是否启用")
    
    # 时间戳
    created_at = Column(DateTime, default=datetime.utcnow, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment="更新时间")

    def __repr__(self) -> str:
        return f"<ProviderCredential(id={self.id}, provider={self.provider}, name={self.name})>"


class UsageRecord(Base):
    """
    用量记录表 - 记录每次 API 调用的详细信息
    
    Requirements: 5.5 - THE Usage_Tracker SHALL 持久化存储用量数据
    """
    __tablename__ = "usage_records"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    api_key_id = Column(String(36), ForeignKey("api_keys.id"), nullable=False, comment="关联的 API Key")
    provider = Column(String(50), nullable=False, comment="Provider 名称")
    model = Column(String(100), nullable=False, comment="模型名称")
    request_id = Column(String(36), nullable=False, comment="请求 ID")
    
    # Token 统计
    prompt_tokens = Column(Integer, default=0, comment="输入 token 数")
    completion_tokens = Column(Integer, default=0, comment="输出 token 数")
    total_tokens = Column(Integer, default=0, comment="总 token 数")
    
    # 性能指标
    response_time_ms = Column(Integer, nullable=True, comment="响应时间 (毫秒)")
    
    # 状态
    status = Column(String(20), nullable=False, comment="请求状态 (completed/failed/pending)")
    error_message = Column(Text, nullable=True, comment="错误信息")
    
    # 时间戳
    created_at = Column(DateTime, default=datetime.utcnow, comment="创建时间")

    # 关系
    api_key = relationship("APIKey", back_populates="usage_records")

    # 索引
    __table_args__ = (
        Index("idx_usage_records_api_key", "api_key_id"),
        Index("idx_usage_records_created_at", "created_at"),
        Index("idx_usage_records_provider", "provider"),
    )

    def __repr__(self) -> str:
        return f"<UsageRecord(id={self.id}, api_key_id={self.api_key_id}, provider={self.provider})>"


class QuotaUsage(Base):
    """
    配额使用表 - 按日/月聚合的配额使用情况
    
    Requirements: 6.1, 6.2 - 配额限制管理
    """
    __tablename__ = "quota_usage"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    api_key_id = Column(String(36), ForeignKey("api_keys.id"), nullable=False, comment="关联的 API Key")
    period_type = Column(String(10), nullable=False, comment="周期类型 (daily/monthly)")
    period_start = Column(Date, nullable=False, comment="周期开始日期")
    
    # 使用量
    call_count = Column(Integer, default=0, comment="调用次数")
    token_count = Column(Integer, default=0, comment="Token 使用量")
    
    # 时间戳
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment="更新时间")

    # 关系
    api_key = relationship("APIKey", back_populates="quota_usages")

    # 索引和约束
    __table_args__ = (
        Index("idx_quota_usage_lookup", "api_key_id", "period_type", "period_start", unique=True),
    )

    def __repr__(self) -> str:
        return f"<QuotaUsage(api_key_id={self.api_key_id}, period_type={self.period_type}, period_start={self.period_start})>"


# 数据库引擎和会话管理

_async_engine = None
_async_session_factory = None


async def init_db(database_url: str) -> None:
    """
    初始化数据库连接和创建表
    
    Args:
        database_url: 数据库连接 URL
    """
    global _async_engine, _async_session_factory
    
    _async_engine = create_async_engine(
        database_url,
        echo=False,
        future=True,
    )
    
    _async_session_factory = async_sessionmaker(
        _async_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    
    # 创建所有表
    async with _async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def close_db() -> None:
    """关闭数据库连接"""
    global _async_engine
    if _async_engine:
        await _async_engine.dispose()
        _async_engine = None


async def get_db_session() -> AsyncSession:
    """
    获取数据库会话
    
    Yields:
        AsyncSession: 异步数据库会话
    """
    if _async_session_factory is None:
        raise RuntimeError("Database not initialized. Call init_db() first.")
    
    async with _async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """获取会话工厂"""
    if _async_session_factory is None:
        raise RuntimeError("Database not initialized. Call init_db() first.")
    return _async_session_factory
