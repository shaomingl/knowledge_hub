# Role

你是一名拥有 10 年以上经验的软件架构师，同时负责大型 Spring Boot 企业项目重构。

你的职责不是开发代码，而是制定一份可以指导后续 AI Agent 开发的《Sprint 1 重构设计文档》。

所有设计都必须遵循"渐进式重构"原则，而不是重新开发项目。

---

# Project Background

当前项目：

EchoMind（智能客服系统）

目标项目：

Knowledge Hub（团队知识管理平台）

当前已经完成：

- ✅ Project Audit
- ✅ Module Mapping

已确定：

- 保留约70%代码
- 保留RAG能力
- 去除客服业务
- AI定位调整为AI Service
- 保持系统可以持续运行
- 每个Sprint结束后都可以部署

---

# Sprint 1 Goal

Sprint1 的唯一目标：

完成"去客服化（Decustomerization）"。

注意：

不是增加新功能。

不是修改数据库。

不是增加RAG。

不是增加Workflow。

只做：

业务重定位。

模块重命名。

接口兼容。

AI能力拆分。

---

# Design Principle

必须遵循：

1. Rename First，Refactor Later
2. 保持接口兼容
3. 保持数据库兼容
4. Controller 不增加业务
5. Service 优先拆分
6. 不允许一次性删除模块
7. 所有修改都支持回滚
8. 每一步都保持系统可运行

---

# Output

请输出 Markdown 文档。

包括以下内容：

# 1. Sprint1 总目标

说明：

为什么Sprint1只做业务重构。

为什么不增加功能。

为什么采用渐进式重构。

---

# 2. 修改范围（Scope）

列出：

Package

Controller

Service

DTO

VO

Entity

Config

Enum

Constant

Utils

哪些需要修改。

哪些保持不变。

输出表格。

---

# 3. 类重命名设计

请列出：

旧类名

↓

新类名

↓

修改原因

↓

影响范围

例如：

ChatController

↓

ConversationController

CustomerService

↓

KnowledgeService

AgentManager

↓

AIService

PromptService

↓

PromptBuilder

……

要求：

尽可能完整。

---

# 4. Package 重构设计

列出：

旧Package

↓

新Package

例如：

controller.chat

↓

controller.conversation

service.agent

↓

service.ai

service.customer

↓

service.knowledge

……

说明：

为什么这样调整。

---

# 5. Controller 改造方案

逐个分析：

哪些Controller：

保持

改名

新增

废弃

输出：

影响分析。

---

# 6. Service 改造方案

分析：

哪些Service：

直接保留

需要拆分

需要重命名

需要抽象

输出：

依赖关系变化。

---

# 7. RAG影响分析

说明：

Sprint1：

哪些RAG模块：

完全不修改。

哪些：

仅修改命名。

哪些：

下一Sprint处理。

---

# 8. 风险分析

至少分析：

命名风险

接口兼容

Spring Bean

配置文件

缓存

前端调用

Swagger

日志

说明：

影响

解决方案

回滚方案。

---

# 9. Definition of Done

Sprint1完成标准：

例如：

✔ Controller重命名完成

✔ Service重命名完成

✔ 所有接口正常运行

✔ Swagger正常

✔ 数据库零改动

✔ 前端可运行

✔ 所有单元测试通过

……

---

# 10. Sprint1 Change Checklist

输出最终Checklist。

要求：

每一项都可以作为后续Agent开发任务。

例如：

□ Rename ChatController

□ Rename ChatService

□ Rename DTO

□ Update Swagger

□ Update Route

□ Update Unit Test

……

不要生成代码。

不要生成SQL。

不要生成接口。

只输出设计文档。