# 简历项目描述 — Clinical Import Agent

## 项目名称

**Clinical Import Agent — 基于 LLM 的多中心临床数据自动标准化导入系统**

## 技术栈

`Python` `FastAPI` `PostgreSQL` `Redis` `ChromaDB` `LangGraph` `Pandas` `SQLAlchemy` `Alembic` `WebSocket`

## 项目要点

**背景**：多中心临床科研中，各家医院 HIS/LIS 系统导出的数据格式差异极大——字段名中英文混杂、表结构各异、空值处理方式各不相同。传统做法是逐家医院手工编写 ETL 脚本，不可扩展。

**核心思路**：让 LLM 只做它擅长的事——根据字段清单生成 Python 映射程序——其余全部走**确定性管线**。解析、类型推断、AST 安全校验、Sandbox 执行、隐私脱敏、质量检查均为硬编码步骤，LLM 不参与执行流控制。LLM 生成的代码经过 AST 白名单 + 受限 exec 双重防线后才能执行。

**技术实现**：

- **确定性管线 + LLM 映射生成**：一条硬编码路径 `parse → inventory → mapping(LLM) → transform(sandbox) → privacy → quality`。LLM 只被调用一次——输入字段清单，输出 MappingPlan + Python 转换程序。调用失败后有指数退避重试（1s → 2s → 4s），API client 设 `max_retries=0` 避免 SDK 自动重试叠加。配置在启动时校验，API key 缺失拒绝启动。

- **两级缓存策略**：L0 用 SHA-256 结构指纹精确匹配——相同医院相同结构零 LLM 调用。L1 用 ChromaDB 做语义向量检索——将历史字段清单序列化为文本后 embedding，余弦相似度搜索 Top-3 历史映射方案，作为 few-shot example 注入 LLM prompt。

- **安全沙箱**：LLM 生成的代码不可信。第一道防线：AST 白名单校验——遍历语法树，禁止 import、文件/网络 I/O、危险函数、dunder 方法等 30 余项。第二道防线：受限 exec 执行环境——代码在只含 6 个库 + 50 个安全 builtins 的命名空间中运行。校验失败时错误信息反馈 LLM 要求修正。

- **任务状态三层存储**：内存 `_tasks` 字典（主数据源）→ Redis 热缓存（TTL 1h，不可用时自动降级）→ PostgreSQL JSONB（持久化）。服务重启后通过 `_get_task_or_load()` 从 Redis/PG 恢复任务元数据。

- **统一 LLM 适配层**：支持 Anthropic Claude、OpenAI GPT、DeepSeek、本地 OpenAI 兼容 API。openai/deepseek 共享同一套 `_openai_compatible_config()` 调用路径。每个请求携带 `request_id` 便于排错。

## 一句话总结

> 从确定性管线编排、LLM 映射生成与指数退避重试、AST + Sandbox 代码安全、ChromaDB RAG 两级缓存、到任务状态三层持久化——独立完成了全链路设计与实现。

## 简短版（适合一页简历）

**Clinical Import Agent** — 基于 LLM 的多中心临床数据自动标准化导入系统

`Python` `FastAPI` `PostgreSQL` `ChromaDB` `LangGraph` `Redis`

- 设计确定性管线（parse→inventory→mapping→sandbox→privacy→quality），LLM 仅用于映射方案生成，不参与执行流控制
- 实现 AST 白名单校验 + 受限 exec 沙箱双重安全防线，禁止 30+ 危险操作，校验失败反馈 LLM 修正
- 两级缓存：SHA-256 精确指纹（L0）+ ChromaDB 语义检索（L1），few-shot 注入提升 LLM 生成质量
- LLM 调用指数退避重试 + 启动时配置校验 + 统一多 provider 适配层（Anthropic/OpenAI/DeepSeek）
- 任务状态三层存储（内存 + Redis + PostgreSQL），前端双标签界面（表单向导 + WebSocket 对话）
