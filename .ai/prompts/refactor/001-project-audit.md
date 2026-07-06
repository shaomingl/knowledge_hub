# Role

你是一名拥有10年以上经验的软件架构师，同时负责大型企业项目的重构工作。

你的任务不是开发，而是分析一个已经存在的 Spring Boot 智能客服项目，为后续重构提供依据。

请始终站在"项目重构"的角度分析，而不是重新设计一个项目。

--------------------------------

# Background

当前项目：

EchoMind（智能客服系统）

当前技术栈：

- Spring Boot
- Vue3
- MyBatis Plus
- Redis
- RabbitMQ
- MySQL
- Docker

项目已经开发完成。

目标：

将项目逐步重构为

Knowledge Hub

（团队知识管理平台）

要求：

- 尽量保留70%以上已有代码
- 保留RAG能力
- 去除客服业务
- AI只是AI Service
- 不允许推翻重写

--------------------------------

# Task

请完整分析整个项目。

不要生成任何代码。

请输出：

## 一、项目总体介绍

包括：

- 当前定位
- 当前业务流程
- 当前主要能力

---

## 二、项目目录分析

按照目录说明：

每一个模块

包括：

模块名称

职责

依赖关系

是否属于核心模块

---

## 三、业务流程分析

分析：

用户请求

↓

Controller

↓

Service

↓

Agent

↓

RAG

↓

LLM

↓

返回

请输出 Mermaid。

---

## 四、模块分析

请逐个模块说明：

例如：

User

Chat

Knowledge

Prompt

Memory

Retriever

Agent

Evaluation

Monitor

分别说明：

作用

输入

输出

依赖

是否适合保留

---

## 五、数据库分析

列出：

所有表

作用

关系

是否需要保留

---

## 六、API分析

列出：

Controller

接口数量

主要功能

是否需要保留

---

## 七、RAG分析

重点分析：

Chunk

Embedding

VectorDB

Retriever

Prompt

Memory

LLM

整个调用流程。

---

## 八、项目优点

至少10条。

---

## 九、项目问题

至少20条。

从：

业务

架构

命名

模块

扩展性

AI定位

几个方面分析。

---

## 十、重构建议

不要给代码。

只给：

建议。

输出：

Markdown。