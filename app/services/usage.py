"""
用量追踪服务模块 - 记录和查询 API 调用统计

Requirements:
- 5.1: WHEN 请求完成时, THE Usage_Tracker SHALL 记录调用的 API_Key、Provider、model、token 数量、响应时间
- 5.2: THE Gateway SHALL 提供 API 查询指定 API_Key 的用量统计
- 5.3: THE Gateway SHALL 提供 API 查询指定 Provider 的用量统计
- 5.4: THE Gateway SHALL 支持按时间范围查询用量统计
- 5.5: THE Usage_Tracker SHALL 持久化存储用量数据
"""

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import UsageRecord


class UsageRecordCreate(BaseModel):
    """用量记录创建模型"""
    api_key_id: str = Field(..., description="关联的 API Key ID")
    provider: str = Field(..., description="Provider 名称")
    model: str = Field(..., description="模型名称")
    request_id: str = Field(..., description="请求 ID")
    prompt_tokens: int = Field(default=0, ge=0, description="输入 token 数")
    completion_tokens: int = Field(default=0, ge=0, description="输出 token 数")
    total_tokens: int = Field(default=0, ge=0, description="总 token 数")
    response_time_ms: Optional[int] = Field(default=None, ge=0, description="响应时间 (毫秒)")
    status: str = Field(..., description="请求状态 (completed/failed/pending)")
    error_message: Optional[str] = Field(default=None, description="错误信息")


class UsageRecordInfo(BaseModel):
    """用量记录信息模型"""
    id: str
    api_key_id: str
    provider: str
    model: str
    request_id: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    response_time_ms: Optional[int]
    status: str
    error_message: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class UsageStats(BaseModel):
    """用量统计模型"""
    total_calls: int = Field(default=0, description="总调用次数")
    successful_calls: int = Field(default=0, description="成功调用次数")
    failed_calls: int = Field(default=0, description="失败调用次数")
    total_prompt_tokens: int = Field(default=0, description="总输入 token 数")
    total_completion_tokens: int = Field(default=0, description="总输出 token 数")
    total_tokens: int = Field(default=0, description="总 token 数")
    avg_response_time_ms: Optional[float] = Field(default=None, description="平均响应时间 (毫秒)")


class UsageTracker:
    """
    用量追踪器
    
    负责记录和查询 API 调用统计
    """
    
    def __init__(self, session: AsyncSession):
        """
        初始化用量追踪器
        
        Args:
            session: 数据库会话
        """
        self._session = session
    
    async def record_usage(self, usage_record: UsageRecordCreate) -> UsageRecordInfo:
        """
        记录一次 API 调用
        
        Requirements: 5.1 - WHEN 请求完成时, THE Usage_Tracker SHALL 记录调用的 
                           API_Key、Provider、model、token 数量、响应时间
        Requirements: 5.5 - THE Usage_Tracker SHALL 持久化存储用量数据
        
        Args:
            usage_record: 用量记录数据
            
        Returns:
            创建的用量记录信息
        """
        db_record = UsageRecord(
            id=str(uuid.uuid4()),
            api_key_id=usage_record.api_key_id,
            provider=usage_record.provider,
            model=usage_record.model,
            request_id=usage_record.request_id,
            prompt_tokens=usage_record.prompt_tokens,
            completion_tokens=usage_record.completion_tokens,
            total_tokens=usage_record.total_tokens,
            response_time_ms=usage_record.response_time_ms,
            status=usage_record.status,
            error_message=usage_record.error_message,
            created_at=datetime.utcnow(),
        )
        
        self._session.add(db_record)
        await self._session.flush()
        
        return UsageRecordInfo(
            id=db_record.id,
            api_key_id=db_record.api_key_id,
            provider=db_record.provider,
            model=db_record.model,
            request_id=db_record.request_id,
            prompt_tokens=db_record.prompt_tokens,
            completion_tokens=db_record.completion_tokens,
            total_tokens=db_record.total_tokens,
            response_time_ms=db_record.response_time_ms,
            status=db_record.status,
            error_message=db_record.error_message,
            created_at=db_record.created_at,
        )
    
    async def get_usage_stats(
        self,
        api_key_id: Optional[str] = None,
        provider: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
    ) -> UsageStats:
        """
        查询用量统计
        
        Requirements: 5.2 - THE Gateway SHALL 提供 API 查询指定 API_Key 的用量统计
        Requirements: 5.3 - THE Gateway SHALL 提供 API 查询指定 Provider 的用量统计
        Requirements: 5.4 - THE Gateway SHALL 支持按时间范围查询用量统计
        
        Args:
            api_key_id: 可选，按 API Key ID 过滤
            provider: 可选，按 Provider 过滤
            start_time: 可选，开始时间
            end_time: 可选，结束时间
            
        Returns:
            用量统计信息
        """
        # 构建过滤条件
        conditions = []
        if api_key_id is not None:
            conditions.append(UsageRecord.api_key_id == api_key_id)
        if provider is not None:
            conditions.append(UsageRecord.provider == provider)
        if start_time is not None:
            conditions.append(UsageRecord.created_at >= start_time)
        if end_time is not None:
            conditions.append(UsageRecord.created_at <= end_time)
        
        # 查询总调用次数
        total_stmt = select(func.count(UsageRecord.id))
        if conditions:
            total_stmt = total_stmt.where(and_(*conditions))
        total_result = await self._session.execute(total_stmt)
        total_calls = total_result.scalar() or 0
        
        # 查询成功调用次数
        success_conditions = conditions + [UsageRecord.status == "completed"]
        success_stmt = select(func.count(UsageRecord.id)).where(and_(*success_conditions))
        success_result = await self._session.execute(success_stmt)
        successful_calls = success_result.scalar() or 0
        
        # 查询失败调用次数
        failed_conditions = conditions + [UsageRecord.status == "failed"]
        failed_stmt = select(func.count(UsageRecord.id)).where(and_(*failed_conditions))
        failed_result = await self._session.execute(failed_stmt)
        failed_calls = failed_result.scalar() or 0
        
        # 查询 token 统计
        token_stmt = select(
            func.coalesce(func.sum(UsageRecord.prompt_tokens), 0),
            func.coalesce(func.sum(UsageRecord.completion_tokens), 0),
            func.coalesce(func.sum(UsageRecord.total_tokens), 0),
        )
        if conditions:
            token_stmt = token_stmt.where(and_(*conditions))
        token_result = await self._session.execute(token_stmt)
        token_row = token_result.one()
        total_prompt_tokens = token_row[0]
        total_completion_tokens = token_row[1]
        total_tokens = token_row[2]
        
        # 查询平均响应时间
        avg_stmt = select(func.avg(UsageRecord.response_time_ms))
        if conditions:
            avg_stmt = avg_stmt.where(and_(*conditions))
        avg_stmt = avg_stmt.where(UsageRecord.response_time_ms.isnot(None))
        avg_result = await self._session.execute(avg_stmt)
        avg_response_time = avg_result.scalar()
        
        return UsageStats(
            total_calls=total_calls,
            successful_calls=successful_calls,
            failed_calls=failed_calls,
            total_prompt_tokens=total_prompt_tokens,
            total_completion_tokens=total_completion_tokens,
            total_tokens=total_tokens,
            avg_response_time_ms=float(avg_response_time) if avg_response_time else None,
        )
    
    async def get_usage_records(
        self,
        api_key_id: Optional[str] = None,
        provider: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[UsageRecordInfo]:
        """
        查询用量记录列表
        
        Args:
            api_key_id: 可选，按 API Key ID 过滤
            provider: 可选，按 Provider 过滤
            start_time: 可选，开始时间
            end_time: 可选，结束时间
            limit: 返回记录数限制
            offset: 偏移量
            
        Returns:
            用量记录列表
        """
        # 构建查询
        stmt = select(UsageRecord)
        
        # 添加过滤条件
        conditions = []
        if api_key_id is not None:
            conditions.append(UsageRecord.api_key_id == api_key_id)
        if provider is not None:
            conditions.append(UsageRecord.provider == provider)
        if start_time is not None:
            conditions.append(UsageRecord.created_at >= start_time)
        if end_time is not None:
            conditions.append(UsageRecord.created_at <= end_time)
        
        if conditions:
            stmt = stmt.where(and_(*conditions))
        
        # 排序和分页
        stmt = stmt.order_by(UsageRecord.created_at.desc())
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self._session.execute(stmt)
        records = result.scalars().all()
        
        return [
            UsageRecordInfo(
                id=record.id,
                api_key_id=record.api_key_id,
                provider=record.provider,
                model=record.model,
                request_id=record.request_id,
                prompt_tokens=record.prompt_tokens,
                completion_tokens=record.completion_tokens,
                total_tokens=record.total_tokens,
                response_time_ms=record.response_time_ms,
                status=record.status,
                error_message=record.error_message,
                created_at=record.created_at,
            )
            for record in records
        ]
    
    async def get_record_by_request_id(self, request_id: str) -> Optional[UsageRecordInfo]:
        """
        根据请求 ID 查询用量记录
        
        Args:
            request_id: 请求 ID
            
        Returns:
            用量记录信息，如果不存在则返回 None
        """
        stmt = select(UsageRecord).where(UsageRecord.request_id == request_id)
        result = await self._session.execute(stmt)
        record = result.scalar_one_or_none()
        
        if record is None:
            return None
        
        return UsageRecordInfo(
            id=record.id,
            api_key_id=record.api_key_id,
            provider=record.provider,
            model=record.model,
            request_id=record.request_id,
            prompt_tokens=record.prompt_tokens,
            completion_tokens=record.completion_tokens,
            total_tokens=record.total_tokens,
            response_time_ms=record.response_time_ms,
            status=record.status,
            error_message=record.error_message,
            created_at=record.created_at,
        )


# 便捷函数

async def create_usage_tracker(session: AsyncSession) -> UsageTracker:
    """
    创建用量追踪器实例
    
    Args:
        session: 数据库会话
        
    Returns:
        UsageTracker 实例
    """
    return UsageTracker(session)
