"""
配额管理服务模块 - 配额检查、消费和重置

Requirements:
- 6.1: THE Gateway SHALL 支持为每个 API_Key 设置每日/每月调用次数限制
- 6.2: THE Gateway SHALL 支持为每个 API_Key 设置每日/每月 token 用量限制
- 6.3: WHEN API_Key 达到配额限制时, THE Gateway SHALL 返回 429 配额超限错误
- 6.4: THE Gateway SHALL 提供 API 查询 API_Key 的当前配额使用情况
- 6.5: WHEN 新的计费周期开始时, THE Gateway SHALL 自动重置配额计数
"""

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import APIKey, QuotaUsage


class QuotaStatus(BaseModel):
    """配额状态模型"""
    api_key_id: str = Field(..., description="API Key ID")
    daily_calls_used: int = Field(default=0, description="今日已用调用次数")
    daily_calls_limit: int = Field(default=1000, description="每日调用次数限制")
    monthly_calls_used: int = Field(default=0, description="本月已用调用次数")
    monthly_calls_limit: int = Field(default=30000, description="每月调用次数限制")
    daily_tokens_used: int = Field(default=0, description="今日已用 token 数")
    daily_tokens_limit: int = Field(default=100000, description="每日 token 限制")
    monthly_tokens_used: int = Field(default=0, description="本月已用 token 数")
    monthly_tokens_limit: int = Field(default=3000000, description="每月 token 限制")


class QuotaExceededError(Exception):
    """配额超限异常"""
    
    def __init__(self, message: str, quota_type: str):
        """
        Args:
            message: 错误消息
            quota_type: 超限类型 (daily_calls/monthly_calls/daily_tokens/monthly_tokens)
        """
        super().__init__(message)
        self.quota_type = quota_type


class QuotaManager:
    """
    配额管理器
    
    负责配额检查、消费和重置
    """
    
    def __init__(self, session: AsyncSession):
        """
        初始化配额管理器
        
        Args:
            session: 数据库会话
        """
        self._session = session
    
    def _get_daily_period_start(self) -> date:
        """获取今日周期开始日期"""
        return date.today()
    
    def _get_monthly_period_start(self) -> date:
        """获取本月周期开始日期"""
        today = date.today()
        return date(today.year, today.month, 1)
    
    async def _get_api_key(self, api_key_id: str) -> Optional[APIKey]:
        """获取 API Key 信息"""
        stmt = select(APIKey).where(APIKey.id == api_key_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def _get_or_create_quota_usage(
        self, 
        api_key_id: str, 
        period_type: str, 
        period_start: date
    ) -> QuotaUsage:
        """
        获取或创建配额使用记录
        
        Args:
            api_key_id: API Key ID
            period_type: 周期类型 (daily/monthly)
            period_start: 周期开始日期
            
        Returns:
            QuotaUsage 记录
        """
        stmt = select(QuotaUsage).where(
            and_(
                QuotaUsage.api_key_id == api_key_id,
                QuotaUsage.period_type == period_type,
                QuotaUsage.period_start == period_start,
            )
        )
        result = await self._session.execute(stmt)
        quota_usage = result.scalar_one_or_none()
        
        if quota_usage is None:
            quota_usage = QuotaUsage(
                api_key_id=api_key_id,
                period_type=period_type,
                period_start=period_start,
                call_count=0,
                token_count=0,
            )
            self._session.add(quota_usage)
            await self._session.flush()
        
        return quota_usage
    
    async def check_quota(self, api_key_id: str) -> QuotaStatus:
        """
        检查配额状态
        
        Requirements: 6.4 - THE Gateway SHALL 提供 API 查询 API_Key 的当前配额使用情况
        
        Args:
            api_key_id: API Key ID
            
        Returns:
            配额状态信息
            
        Raises:
            ValueError: 如果 API Key 不存在
        """
        api_key = await self._get_api_key(api_key_id)
        if api_key is None:
            raise ValueError(f"API Key not found: {api_key_id}")
        
        daily_period = self._get_daily_period_start()
        monthly_period = self._get_monthly_period_start()
        
        daily_usage = await self._get_or_create_quota_usage(
            api_key_id, "daily", daily_period
        )
        monthly_usage = await self._get_or_create_quota_usage(
            api_key_id, "monthly", monthly_period
        )
        
        return QuotaStatus(
            api_key_id=api_key_id,
            daily_calls_used=daily_usage.call_count,
            daily_calls_limit=api_key.daily_call_limit,
            monthly_calls_used=monthly_usage.call_count,
            monthly_calls_limit=api_key.monthly_call_limit,
            daily_tokens_used=daily_usage.token_count,
            daily_tokens_limit=api_key.daily_token_limit,
            monthly_tokens_used=monthly_usage.token_count,
            monthly_tokens_limit=api_key.monthly_token_limit,
        )
    
    async def consume_quota(
        self, 
        api_key_id: str, 
        calls: int = 1, 
        tokens: int = 0
    ) -> bool:
        """
        消费配额
        
        Requirements: 6.1, 6.2, 6.3 - 配额限制和超限处理
        
        Args:
            api_key_id: API Key ID
            calls: 调用次数 (默认 1)
            tokens: token 数量 (默认 0)
            
        Returns:
            是否成功消费配额
            
        Raises:
            ValueError: 如果 API Key 不存在
            QuotaExceededError: 如果配额超限
        """
        api_key = await self._get_api_key(api_key_id)
        if api_key is None:
            raise ValueError(f"API Key not found: {api_key_id}")
        
        daily_period = self._get_daily_period_start()
        monthly_period = self._get_monthly_period_start()
        
        daily_usage = await self._get_or_create_quota_usage(
            api_key_id, "daily", daily_period
        )
        monthly_usage = await self._get_or_create_quota_usage(
            api_key_id, "monthly", monthly_period
        )
        
        # 检查每日调用次数限制
        if daily_usage.call_count + calls > api_key.daily_call_limit:
            raise QuotaExceededError(
                f"Daily call limit exceeded: {daily_usage.call_count + calls} > {api_key.daily_call_limit}",
                "daily_calls"
            )
        
        # 检查每月调用次数限制
        if monthly_usage.call_count + calls > api_key.monthly_call_limit:
            raise QuotaExceededError(
                f"Monthly call limit exceeded: {monthly_usage.call_count + calls} > {api_key.monthly_call_limit}",
                "monthly_calls"
            )
        
        # 检查每日 token 限制
        if daily_usage.token_count + tokens > api_key.daily_token_limit:
            raise QuotaExceededError(
                f"Daily token limit exceeded: {daily_usage.token_count + tokens} > {api_key.daily_token_limit}",
                "daily_tokens"
            )
        
        # 检查每月 token 限制
        if monthly_usage.token_count + tokens > api_key.monthly_token_limit:
            raise QuotaExceededError(
                f"Monthly token limit exceeded: {monthly_usage.token_count + tokens} > {api_key.monthly_token_limit}",
                "monthly_tokens"
            )
        
        # 更新配额使用量
        daily_usage.call_count += calls
        daily_usage.token_count += tokens
        daily_usage.updated_at = datetime.utcnow()
        
        monthly_usage.call_count += calls
        monthly_usage.token_count += tokens
        monthly_usage.updated_at = datetime.utcnow()
        
        await self._session.flush()
        
        return True
    
    async def reset_quota(self, api_key_id: str, period: str) -> None:
        """
        重置配额
        
        Requirements: 6.5 - WHEN 新的计费周期开始时, THE Gateway SHALL 自动重置配额计数
        
        Args:
            api_key_id: API Key ID
            period: 周期类型 (daily/monthly)
            
        Raises:
            ValueError: 如果 API Key 不存在或周期类型无效
        """
        if period not in ("daily", "monthly"):
            raise ValueError(f"Invalid period type: {period}. Must be 'daily' or 'monthly'")
        
        api_key = await self._get_api_key(api_key_id)
        if api_key is None:
            raise ValueError(f"API Key not found: {api_key_id}")
        
        if period == "daily":
            period_start = self._get_daily_period_start()
        else:
            period_start = self._get_monthly_period_start()
        
        quota_usage = await self._get_or_create_quota_usage(
            api_key_id, period, period_start
        )
        
        quota_usage.call_count = 0
        quota_usage.token_count = 0
        quota_usage.updated_at = datetime.utcnow()
        
        await self._session.flush()
    
    async def can_consume(
        self, 
        api_key_id: str, 
        calls: int = 1, 
        tokens: int = 0
    ) -> tuple[bool, Optional[str]]:
        """
        检查是否可以消费配额（不实际消费）
        
        Args:
            api_key_id: API Key ID
            calls: 调用次数 (默认 1)
            tokens: token 数量 (默认 0)
            
        Returns:
            (是否可以消费, 超限类型或 None)
        """
        try:
            api_key = await self._get_api_key(api_key_id)
            if api_key is None:
                return False, "api_key_not_found"
            
            daily_period = self._get_daily_period_start()
            monthly_period = self._get_monthly_period_start()
            
            daily_usage = await self._get_or_create_quota_usage(
                api_key_id, "daily", daily_period
            )
            monthly_usage = await self._get_or_create_quota_usage(
                api_key_id, "monthly", monthly_period
            )
            
            if daily_usage.call_count + calls > api_key.daily_call_limit:
                return False, "daily_calls"
            
            if monthly_usage.call_count + calls > api_key.monthly_call_limit:
                return False, "monthly_calls"
            
            if daily_usage.token_count + tokens > api_key.daily_token_limit:
                return False, "daily_tokens"
            
            if monthly_usage.token_count + tokens > api_key.monthly_token_limit:
                return False, "monthly_tokens"
            
            return True, None
            
        except Exception:
            return False, "error"


# 便捷函数

async def create_quota_manager(session: AsyncSession) -> QuotaManager:
    """
    创建配额管理器实例
    
    Args:
        session: 数据库会话
        
    Returns:
        QuotaManager 实例
    """
    return QuotaManager(session)
