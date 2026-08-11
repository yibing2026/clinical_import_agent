# 临床数据导入 Agent — 实现总结

## 核心架构决策

### 管线：一条确定性路径

上传后的数据流是**硬编码的**，不走 Agent 自主决策：

```
parse → inventory → mapping(LLM+retry) → transform(sandbox) → privacy → quality → dry_run_ready
```

`_run_deterministic_pipeline()`（[upload.py](src/clinical_import_agent/api/upload.py)）是唯一的执行路径。LLM 只被调用一次——生成 mapping plan + transformation program，不做执行流控制。

LangGraph agent（[langgraph_agent.py](src/clinical_import_agent/services/langgraph_agent.py)）保留在代码库中，供未来的对话式交互使用，但不参与上传管线。

### LLM：生成代码，不控制流程

| LLM 做 | 确定性系统做 |
|--------|-------------|
| 根据字段清单生成 MappingPlan JSON | 文件解析、字段清单构建、类型推断 |
| 生成 Python 转换程序（transformation_program） | AST 白名单校验 + Sandbox 受限执行 |
| 校验失败后按错误提示修正代码 | 隐私脱敏、10 项质量检查、写库 |

LLM 的 `AsyncOpenAI` client 设置 `max_retries=0`——重试逻辑完全由 `MappingService.generate()` 的指数退避循环控制，避免 SDK 自动重试和业务层重试叠加。

### 指数退避重试

```python
# mapping_service.py
for attempt in range(1, max_retries + 2):      # 1 initial + N retries
    try:
        plan = await self._llm.analyze(...)
    except Exception as exc:
        delay = base_delay * (2 ** (attempt - 1))   # 1s → 2s → 4s
        await asyncio.sleep(delay)
        continue
    validation = validate_transformation_code(plan.transformation_program)
    if validation.is_valid:
        return plan, issues
```

配置项：`LLM_TIMEOUT_SECONDS`（默认 60s）、`LLM_RETRY_BASE_DELAY_SECONDS`（默认 1s）、`MAX_LLM_RETRIES`（默认 3）。

### 启动时配置校验

`config.py` 的 `validate_llm_configuration()` 在 `main.py` lifespan 中调用。如果 API key 缺失、模型名空白、base URL 格式错误，应用**拒绝启动**而非等到上传时才报错。demo 模式和 local provider 跳过此校验。

### 任务状态三层存储

```
_tasks (内存 dict) ─── 主数据源（最快）
  ├─ Redis (fire-and-forget) ─── 热缓存（TTL 1h，不可用时跳过）
  └─ PostgreSQL (JSONB) ─── 持久化（async persist）
```

`_get_task_or_load()` 按 内存 → Redis → PG 的顺序恢复任务状态。DataFrame（`_tables`）不持久化——服务重启后需重跑管线才能恢复 dry-run 预览。

### 统一 LLM 适配层

```python
# llm_service.py
def _openai_compatible_config() -> tuple[str, str, str]:
    """openai / deepseek 共享同一套 AsyncOpenAI 调用"""
    if self._provider == "deepseek":
        return settings.deepseek_model, settings.deepseek_api_key, settings.deepseek_base_url
    elif self._provider == "openai":
        return settings.openai_model, settings.openai_api_key, settings.openai_base_url
```

支持 providers：`anthropic` / `openai` / `deepseek` / `local`。`deepseek` 和 `openai` 走同一个 `_call_openai()` 方法（OpenAI 兼容 API）。

### 两级缓存：指纹 + RAG

| 层级 | 技术 | 命中条件 | LLM 调用次数 |
|------|------|----------|-------------|
| L0 | SHA-256 结构指纹 | 完全相同结构 | 0 |
| L1 | ChromaDB 语义检索 | 语义相似注入 prompt | 1 |

缓存命中后仍会跑一次 AST 校验——安全规则可能升级，校验失败则删缓存重新生成。

## 安全机制

### AST 白名单校验
`ast_validator.py` 遍历 Python 语法树，拦截：import 语句、exec/eval/open/compile、危险属性链、dunder 方法。30+ 禁止项，违规信息反馈 LLM 重新生成。

### Sandbox 受限执行
`sandbox.py` 在只含 6 个库 + 50 个安全 builtins 的命名空间中执行 `exec(code, ns, ns)`。共享 namespace 确保闭包正确工作。内置 helpers：`clean_value()`、`safe_float()`、`safe_int()`。

### 隐私保护
- 发送给 LLM 的字段清单中，高风险字段的 `sample_values` 显示为 `[REDACTED]`
- 转换后：直接标识符列 drop，准标识符 BLAKE2b+盐 哈希

## 前端

单文件 `static/upload.html`，两个标签页：
- **表单上传**：5 步向导（填信息 → 上传 → 进度 → dry-run 预览 → 确认导入）
- **对话模式**：WebSocket 实时聊天，Agent 展示思考过程

`/docs` 通过 `target="_blank"` 在新标签页打开，不丢失聊天状态。

## 管线进度追踪

```
5%   ─ 存储文件
10%  ─ 开始管线
15%  ─ 解析文件
25%  ─ 构建字段清单
35%  ─ LLM 生成映射方案（最耗时步骤）
50%  ─ 执行转换程序
65%  ─ 隐私保护
75%  ─ 质量检查
85%  ─ 等待用户确认 dry-run
90%  ─ 写入数据库
100% ─ 完成
```

## 启动

```bash
python start.py
# 或: cd src && uvicorn clinical_import_agent.main:app --reload --host 0.0.0.0 --port 8000
```

## 测试

```bash
pytest tests/                        # 全部
pytest tests/test_ast_validator.py   # 单个
```

## 当前限制

- **DataFrame 不持久化**：重启后 dry-run 需重跑管线
- **会话存储内存**：对话 Agent 的 session 重启丢失
- **LLM 调用同步等待**：生成映射方案期间 pipeline 阻塞
- **无流式输出**：思考过程一次性返回（非 streaming）

## 与之前版本的差异

v0.2（当前）vs v0.1（初版）：

| 方面 | v0.1 | v0.2 |
|------|------|------|
| 管线 | LangGraph Agent 先跑 + 无条件 fallback | 一条确定性路径 |
| LLM 调用 | Agent 1 次 + fallback 1 次（可能重复） | 恰好 1 次（MappingService） |
| LLM 重试 | 固定 3 次，无延迟 | 指数退避，max_retries=0 on SDK |
| 启动校验 | 无 | validate_llm_configuration() |
| 任务恢复 | _tasks 内存 only | _get_task_or_load (内存→Redis→PG) |
| 总上传大小 | 无限制 | total_size ≤ max_upload_size_mb |
| DeepSeek | 不支持 | 完整支持 |
| LLM 适配层 | 两套独立调用 | _openai_compatible_config() 统一 |
