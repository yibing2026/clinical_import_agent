# 临床数据导入 Agent

基于 LLM 的多中心医院临床数据自动标准化导入系统。

## 核心理念

传统 ETL 为每家医院手写脚本。本系统让 LLM **只做它擅长的事**——根据字段清单生成 Python 映射程序——而解析、转换执行、隐私脱敏、质量检查全部走**确定性管线**。LLM 生成的代码在 AST 校验 + Sandbox 双重安全机制下执行，不可信代码无法接触文件系统、网络或数据库。

## 技术栈

| 层级 | 技术 |
|------|------|
| API | FastAPI 0.110+, Uvicorn, WebSocket |
| LLM | Anthropic Claude / OpenAI GPT / DeepSeek / 本地 OpenAI 兼容 API |
| RAG | ChromaDB 0.5+（嵌入式，all-MiniLM-L6-v2, cosine 距离） |
| 数据库 | PostgreSQL 15+ (asyncpg + SQLAlchemy 2.0+), Alembic 迁移 |
| 缓存 | Redis 5.0+ (可选，不可用时自动降级) |
| ETL | Pandas 2.2+, NumPy, openpyxl, xlrd, pdfplumber |
| 安全 | AST 白名单校验 + 受限 exec() 沙箱 |
| 前端 | 单文件 HTML（表单上传 + 对话模式双标签，WebSocket 实时通信） |

## 快速开始

### 1. 安装

```bash
cd clinical_import_agent
pip install -e ".[dev]"
```

### 2. 配置

```bash
cp .env.example .env
```

编辑 `.env`：

```env
LLM_PROVIDER=deepseek            # anthropic / openai / deepseek / local
DEEPSEEK_API_KEY=sk-...
DEEPSEEK_MODEL=deepseek-chat
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1

DATABASE_URL=postgresql+asyncpg://postgres:password@localhost:5432/clinical_import
REDIS_URL=redis://localhost:6379/0
```

### 3. 启动数据库

```bash
docker run -d --name clinical-pg -e POSTGRES_PASSWORD=password -e POSTGRES_DB=clinical_import -p 5432:5432 postgres:15
```

### 4. 运行迁移

```bash
cd src && alembic upgrade head
```

### 5. 启动

```bash
python start.py
# 或: cd src && uvicorn clinical_import_agent.main:app --reload --host 0.0.0.0 --port 8000
```

打开 **http://localhost:8000**（表单 + 对话双标签），API 文档在 **http://localhost:8000/docs**（新标签页打开）。

## 使用方式

### 表单上传（推荐）

1. 打开 http://localhost:8000（「表单上传」标签）
2. 填写医院名称、编码，上传数据文件
3. 等待处理 → dry-run 预览 → 确认导入 → 下载导出

### 对话模式

切换到「对话模式」标签，用自然语言描述需求，Agent 展示思考过程并执行操作。WebSocket 实时通信。

### REST API

```bash
curl -X POST http://localhost:8000/api/v1/tasks/upload \
  -F "hospital_name=协和医院" \
  -F "hospital_code=PUMCH" \
  -F "files=@data.xlsx"
```

## 管线流程

```
上传 → 解析文件 → 构建字段清单
     → LLM 生成映射方案（含指数退避重试）
     → AST 校验 + Sandbox 执行转换代码
     → 隐私脱敏（删除直接标识符、伪匿名化准标识符）
     → 10 项质量检查 + 自动修复
     → dry_run_ready → 用户预览确认
     → 写入 PostgreSQL → 导出 ZIP
```

## LLM 的职责边界

| LLM 做 | 确定性系统做 |
|--------|-------------|
| 分析字段清单，生成 MappingPlan + Python 转换程序 | 文件解析、类型推断、字段清单构建 |
| 校验失败后按错误提示修正代码 | AST 白名单校验（30+ 禁止项） |
| — | Sandbox 受限执行（open/eval/os 均不可用） |
| — | 隐私脱敏、质量检查、写入数据库 |

LLM **不控制执行流**，不决定 pipeline 步骤顺序。它只被调用一次（生成映射方案），调用失败后有指数退避重试。

## 安全机制

### AST 白名单校验
遍历 Python 语法树，禁止：import、文件/网络 I/O、exec/eval/compile、dunder 方法、危险属性链（os.system 等）

### Sandbox 受限执行
代码在只含 pandas、numpy、math、statistics、datetime、json 和 50 个安全 builtins 的命名空间中执行。`open`、`eval`、`__import__` 不可用，print 替换为空函数。

### 隐私保护
- **发送 LLM 前**：高风险字段的 sample_values 显示为 [REDACTED]
- **转换后**：直接标识符列 drop，准标识符 BLAKE2b+盐 哈希

## 两级缓存

| 层级 | 技术 | 命中条件 | LLM 调用 |
|------|------|----------|----------|
| L0 | SHA-256 结构指纹 | 完全相同结构 | 0 |
| L1 | ChromaDB 语义检索 | 语义相似（作为 few-shot 注入） | 1 |

## 当前限制

- **DataFrame 不持久化**：服务重启后 dry-run 预览需要重跑管线
- **会话存储在内存**：对话 Agent 的 session 重启后丢失
- **单任务串行处理**：LLM 生成映射方案是同步等待的

## 支持的文件格式

xlsx, xls, csv, pdf, zip, tar, tgz — 通过文件签名（magic bytes）识别真实格式

## 测试

```bash
pytest tests/                        # 全部
pytest tests/test_ast_validator.py   # 单个
PYTHONPATH=src pytest tests/         # 如遇导入问题
```
