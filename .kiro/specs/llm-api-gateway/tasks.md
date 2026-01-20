# Implementation Plan: LLM API Gateway

## Overview

基于 Python + FastAPI 构建 LLM API Gateway，采用适配器模式支持多提供商，使用 SQLite 作为数据存储。实现按照核心功能优先、测试跟随的原则进行。

## Tasks

- [x] 1. 项目初始化和基础架构
  - [x] 1.1 创建项目结构和依赖配置
    - 创建 `pyproject.toml` 配置 Python 项目
    - 创建 `requirements.txt` 包含 FastAPI, uvicorn, httpx, pydantic, sqlalchemy, cryptography, hypothesis
    - 创建基础目录结构 `app/`, `tests/`
    - _Requirements: 1.1_

  - [x] 1.2 实现配置管理模块
    - 创建 `app/config.py` 管理环境变量和配置
    - 支持数据库路径、加密密钥、默认 Provider 等配置
    - _Requirements: 7.2_

  - [x] 1.3 创建数据库模型和初始化
    - 创建 `app/models/database.py` 定义 SQLAlchemy 模型
    - 实现 api_keys, provider_credentials, usage_records, quota_usage 表
    - 创建数据库初始化脚本
    - _Requirements: 3.1, 4.1, 5.5_

- [x] 2. 核心数据模型
  - [x] 2.1 实现请求和响应模型
    - 创建 `app/models/request.py` 定义 GenerateRequest
    - 创建 `app/models/response.py` 定义 GenerateResponse, ErrorResponse
    - _Requirements: 1.2, 8.2_

  - [x] 2.2 编写请求模型属性测试
    - **Property 1: Request Format Validation**
    - **Validates: Requirements 1.2**

- [ ] 3. Provider 适配器实现
  - [x] 3.1 实现适配器基类
    - 创建 `app/adapters/base.py` 定义 ProviderAdapter 抽象基类
    - 定义 generate(), get_task_status(), validate_request() 方法
    - _Requirements: 1.4, 1.5, 2.4_

  - [x] 3.2 实现 OneRouter 适配器
    - 创建 `app/adapters/onerouter.py`
    - 实现 OpenAI 兼容的 chat completions 调用
    - 处理请求/响应格式转换
    - _Requirements: 2.1, 1.4, 1.5_

  - [x] 3.3 实现 Wavespeed 适配器
    - 创建 `app/adapters/wavespeed.py`
    - 实现异步任务提交和状态查询
    - 处理请求/响应格式转换
    - _Requirements: 2.2, 1.4, 1.5_

  - [x] 3.4 实现 LibLib 适配器
    - 创建 `app/adapters/liblib.py`
    - 实现 AccessKey/SecretKey 签名认证
    - 处理请求/响应格式转换
    - _Requirements: 2.3, 1.4, 1.5_

  - [x] 3.5 编写适配器属性测试
    - **Property 3: Request-Response Round Trip**
    - **Validates: Requirements 1.4, 1.5**

- [x] 4. 认证和授权服务
  - [x] 4.1 实现加密工具
    - 创建 `app/utils/crypto.py`
    - 实现 API Key 哈希、Provider 凭据加密/解密
    - _Requirements: 4.5_

  - [ ]* 4.2 编写加密属性测试
    - **Property 7: Credential Encryption Round Trip**
    - **Validates: Requirements 4.1, 4.5**

  - [x] 4.3 实现认证服务
    - 创建 `app/services/auth.py`
    - 实现 API Key 验证、Provider 访问权限检查
    - _Requirements: 3.2, 3.3, 3.4, 3.5_

  - [ ]* 4.4 编写认证属性测试
    - **Property 5: API Key Authentication**
    - **Property 6: Provider Access Control**
    - **Validates: Requirements 3.2, 3.3, 3.4, 3.5**

- [x] 5. Checkpoint - 核心服务验证
  - 确保所有测试通过，如有问题请询问用户

- [x] 6. 请求路由服务
  - [x] 6.1 实现请求路由器
    - 创建 `app/services/router.py`
    - 实现 Provider 选择逻辑、默认 Provider 处理
    - _Requirements: 1.3, 7.1, 7.2_

  - [x] 6.2 编写路由属性测试
    - **Property 2: Provider Routing Correctness**
    - **Property 15: Default Provider Routing**
    - **Validates: Requirements 1.3, 7.1, 7.2**

- [x] 7. 用量追踪服务
  - [x] 7.1 实现用量追踪器
    - 创建 `app/services/usage.py`
    - 实现用量记录、统计查询
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5_

  - [ ]* 7.2 编写用量追踪属性测试
    - **Property 9: Usage Record Completeness**
    - **Property 10: Usage Query Correctness**
    - **Property 11: Usage Persistence Round Trip**
    - **Validates: Requirements 5.1, 5.2, 5.3, 5.4, 5.5**

- [x] 8. 配额管理服务
  - [x] 8.1 实现配额管理器
    - 创建 `app/services/quota.py`
    - 实现配额检查、消费、重置
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5_

  - [ ]* 8.2 编写配额属性测试
    - **Property 12: Quota Enforcement**
    - **Property 13: Quota Query Accuracy**
    - **Property 14: Quota Reset Correctness**
    - **Validates: Requirements 6.1, 6.2, 6.3, 6.4, 6.5**

- [x] 9. Checkpoint - 服务层验证
  - 确保所有测试通过，如有问题请询问用户

- [x] 10. 错误处理
  - [x] 10.1 实现统一错误处理
    - 创建 `app/utils/errors.py`
    - 定义错误码、异常类、错误响应转换
    - _Requirements: 8.1, 8.2, 8.3, 8.5_

  - [ ]* 10.2 编写错误处理属性测试
    - **Property 17: Error Response Format**
    - **Property 18: Invalid Request Rejection**
    - **Property 19: Internal Error Safety**
    - **Validates: Requirements 8.1, 8.2, 8.3, 8.5**

- [x] 11. API 路由实现
  - [x] 11.1 实现生成接口
    - 创建 `app/api/routes/generate.py`
    - 实现 POST /api/v1/generate 和 POST /api/v1/chat/completions
    - 实现 GET /api/v1/tasks/{task_id}
    - _Requirements: 1.1, 1.2, 1.3_

  - [x] 11.2 实现管理接口
    - 创建 `app/api/routes/admin.py`
    - 实现 API Key CRUD 接口
    - 实现 Provider 凭据管理接口
    - _Requirements: 3.1, 4.1, 4.2, 4.4_

  - [ ]* 11.3 编写 API Key CRUD 属性测试
    - **Property 4: API Key CRUD Round Trip**
    - **Validates: Requirements 3.1**

  - [x] 11.4 实现用量接口
    - 创建 `app/api/routes/usage.py`
    - 实现用量统计和配额查询接口
    - _Requirements: 5.2, 5.3, 5.4, 6.4_

  - [x] 11.5 实现依赖注入
    - 创建 `app/api/dependencies.py`
    - 实现认证依赖、数据库会话依赖
    - _Requirements: 3.2_

- [x] 12. 应用入口和集成
  - [x] 12.1 创建 FastAPI 应用入口
    - 创建 `app/main.py`
    - 注册所有路由、中间件、异常处理器
    - 初始化数据库和适配器
    - _Requirements: 1.1_

  - [ ]* 12.2 编写集成测试
    - 测试完整的请求-响应流程
    - 测试认证和授权流程
    - _Requirements: 1.1, 3.2, 3.5_

- [ ] 13. Final Checkpoint - 完整系统验证
  - 确保所有测试通过，如有问题请询问用户

## Notes

- 标记 `*` 的任务为可选测试任务，可跳过以加快 MVP 开发
- 每个任务都引用了具体的需求条款以便追溯
- Checkpoint 任务用于阶段性验证
- 属性测试使用 Hypothesis 库，每个测试至少运行 100 次迭代
