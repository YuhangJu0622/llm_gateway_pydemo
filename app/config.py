"""
配置管理模块 - 管理环境变量和应用配置

Requirements: 7.2 - WHERE 配置了默认 Provider, THE Request_Router SHALL 在未指定 Provider 时使用默认配置
"""

import os
from functools import lru_cache
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """应用配置类，支持从环境变量加载配置"""

    # 应用基础配置
    app_name: str = Field(default="LLM API Gateway", description="应用名称")
    app_version: str = Field(default="0.1.0", description="应用版本")
    debug: bool = Field(default=False, description="调试模式")

    # 数据库配置
    database_url: str = Field(
        default="sqlite+aiosqlite:///./llm_gateway.db",
        description="数据库连接 URL",
    )

    # 加密配置
    encryption_key: str = Field(
        default="",
        description="用于加密 Provider 凭据的密钥 (Fernet key)",
    )

    # Provider 配置
    default_provider: Optional[str] = Field(
        default=None,
        description="默认 Provider，未指定时使用此配置",
    )
    supported_providers: list[str] = Field(
        default=["onerouter", "wavespeed", "liblib"],
        description="支持的 Provider 列表",
    )

    # API 配置
    api_prefix: str = Field(default="/api/v1", description="API 路由前缀")

    # 配额默认值
    default_daily_call_limit: int = Field(
        default=1000, description="默认每日调用次数限制"
    )
    default_monthly_call_limit: int = Field(
        default=30000, description="默认每月调用次数限制"
    )
    default_daily_token_limit: int = Field(
        default=100000, description="默认每日 token 限制"
    )
    default_monthly_token_limit: int = Field(
        default=3000000, description="默认每月 token 限制"
    )

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore",
    }


@lru_cache
def get_settings() -> Settings:
    """获取配置单例，使用 lru_cache 确保只创建一次"""
    return Settings()
