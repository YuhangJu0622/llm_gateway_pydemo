# Requirements Document

## Introduction

LLM API Gateway 是一个基于 Python 的中间层服务，用于统一管理和分发团队内部多个网站对 LLM 服务提供商（OneRouter、Wavespeed、LibLib）的 API 调用。该系统作为统一入口，屏蔽不同提供商的接口差异，提供统一的调用方式、密钥管理、用量统计和配额控制。

## Glossary

- **Gateway**: LLM API Gateway 中间层服务
- **Provider**: LLM 服务提供商（OneRouter、Wavespeed、LibLib）
- **Provider_Adapter**: 针对特定提供商的适配器，负责将统一请求转换为提供商特定格式
- **Client_App**: 调用 Gateway 的客户端应用（团队内部的各个网站）
- **API_Key**: Gateway 分发给 Client_App 的访问密钥
- **Provider_Credential**: Gateway 存储的各 Provider 的认证凭据
- **Request_Router**: 请求路由器，根据策略选择目标 Provider
- **Usage_Tracker**: 用量追踪器，记录 API 调用统计

## Requirements

### Requirement 1: 统一 API 接口

**User Story:** As a 网站开发者, I want to 通过统一的 API 接口调用不同的 LLM 提供商, so that 我不需要为每个提供商编写不同的调用代码。

#### Acceptance Criteria

1. THE Gateway SHALL 提供统一的 REST API 接口用于文本生成请求
2. WHEN Client_App 发送请求时, THE Gateway SHALL 接受包含 provider、model、prompt 等参数的标准请求格式
3. WHEN 请求指定特定 Provider 时, THE Request_Router SHALL 将请求路由到对应的 Provider_Adapter
4. THE Provider_Adapter SHALL 将统一请求格式转换为 Provider 特定的 API 格式
5. THE Provider_Adapter SHALL 将 Provider 响应转换为统一的响应格式返回给 Client_App

### Requirement 2: 多提供商支持

**User Story:** As a 系统管理员, I want to 支持 OneRouter、Wavespeed、LibLib 三种提供商, so that 团队可以灵活选择不同的 LLM 服务。

#### Acceptance Criteria

1. THE Gateway SHALL 支持 OneRouter 提供商的 API 调用
2. THE Gateway SHALL 支持 Wavespeed 提供商的 API 调用
3. THE Gateway SHALL 支持 LibLib 提供商的 API 调用
4. WHEN 添加新的 Provider 时, THE Gateway SHALL 通过实现 Provider_Adapter 接口来扩展支持
5. THE Gateway SHALL 为每个 Provider 独立管理 Provider_Credential

### Requirement 3: API 密钥管理

**User Story:** As a 系统管理员, I want to 为每个客户端应用分配独立的 API 密钥, so that 我可以控制和追踪每个应用的访问。

#### Acceptance Criteria

1. THE Gateway SHALL 支持创建、查看、禁用 API_Key
2. WHEN Client_App 发送请求时, THE Gateway SHALL 验证请求中的 API_Key 有效性
3. IF API_Key 无效或已禁用, THEN THE Gateway SHALL 返回 401 未授权错误
4. THE Gateway SHALL 支持为每个 API_Key 设置允许访问的 Provider 列表
5. WHEN API_Key 尝试访问未授权的 Provider 时, THE Gateway SHALL 返回 403 禁止访问错误

### Requirement 4: Provider 凭据管理

**User Story:** As a 系统管理员, I want to 集中管理各提供商的 API 凭据, so that 客户端应用无需直接持有提供商密钥。

#### Acceptance Criteria

1. THE Gateway SHALL 支持安全存储各 Provider 的 Provider_Credential
2. THE Gateway SHALL 支持为同一 Provider 配置多个 Provider_Credential
3. WHEN 发送请求到 Provider 时, THE Gateway SHALL 使用存储的 Provider_Credential 进行认证
4. THE Gateway SHALL 支持更新和删除 Provider_Credential
5. THE Gateway SHALL 对存储的 Provider_Credential 进行加密保护

### Requirement 5: 用量统计

**User Story:** As a 系统管理员, I want to 查看每个客户端应用的 API 调用统计, so that 我可以了解资源使用情况。

#### Acceptance Criteria

1. WHEN 请求完成时, THE Usage_Tracker SHALL 记录调用的 API_Key、Provider、model、token 数量、响应时间
2. THE Gateway SHALL 提供 API 查询指定 API_Key 的用量统计
3. THE Gateway SHALL 提供 API 查询指定 Provider 的用量统计
4. THE Gateway SHALL 支持按时间范围查询用量统计
5. THE Usage_Tracker SHALL 持久化存储用量数据

### Requirement 6: 配额控制

**User Story:** As a 系统管理员, I want to 为每个客户端应用设置调用配额, so that 我可以防止资源被过度使用。

#### Acceptance Criteria

1. THE Gateway SHALL 支持为每个 API_Key 设置每日/每月调用次数限制
2. THE Gateway SHALL 支持为每个 API_Key 设置每日/每月 token 用量限制
3. WHEN API_Key 达到配额限制时, THE Gateway SHALL 返回 429 配额超限错误
4. THE Gateway SHALL 提供 API 查询 API_Key 的当前配额使用情况
5. WHEN 新的计费周期开始时, THE Gateway SHALL 自动重置配额计数

### Requirement 7: 请求路由策略

**User Story:** As a 网站开发者, I want to 灵活指定请求的路由策略, so that 我可以根据需求选择最合适的提供商。

#### Acceptance Criteria

1. WHEN 请求明确指定 Provider 时, THE Request_Router SHALL 直接路由到指定 Provider
2. WHERE 配置了默认 Provider, THE Request_Router SHALL 在未指定 Provider 时使用默认配置
3. IF 目标 Provider 不可用, THEN THE Gateway SHALL 返回 503 服务不可用错误并包含错误详情

### Requirement 8: 错误处理

**User Story:** As a 网站开发者, I want to 获得清晰的错误信息, so that 我可以快速定位和解决问题。

#### Acceptance Criteria

1. WHEN Provider 返回错误时, THE Gateway SHALL 将错误转换为统一的错误响应格式
2. THE Gateway SHALL 在错误响应中包含错误码、错误消息、请求 ID
3. IF 请求参数无效, THEN THE Gateway SHALL 返回 400 错误并说明具体的参数问题
4. THE Gateway SHALL 记录所有错误到日志系统
5. WHEN 发生内部错误时, THE Gateway SHALL 返回 500 错误但不暴露内部实现细节
