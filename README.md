# MindSight「心知」

本地优先的个人心情记录与知识管理一体化笔记系统：卡片式速记（心情卡/知识卡）、时间流、全文搜索、基于个人笔记的 RAG 问答（引用溯源、流式输出）。

技术栈：FastAPI + SQLAlchemy 2.0 + MySQL 8（FULLTEXT ngram）+ Chroma；Vue3 + Vite + Element Plus；LLM 走统一抽象层（默认 Ollama 本地模型，无 Ollama 时 MOCK 兜底）。

## 目录结构

```
backend/     # FastAPI 应用（app/models、routers、services、llm、tests）
frontend/    # Vue3 + Vite
docs/        # 所有规范与 spec（唯一事实来源）
```

## 启动步骤

### 1. 数据库（小皮面板 MySQL 8）

启动小皮面板里的 MySQL 8.0，并建库：

```sql
CREATE DATABASE mindsight DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
```

### 2. 后端

```powershell
conda activate bishe
cd backend
pip install -r requirements.txt
# 复制 .env.example 为 .env 并填写 DB_URL（真实密钥不入库）
uvicorn app.main:app --reload
```

访问 http://127.0.0.1:8000/docs 查看 API 文档，`GET /api/health` 返回 `{"status":"ok"}`。

### 3. 前端

```powershell
cd frontend
npm install
npm run dev
```

访问 http://127.0.0.1:5173，Vite 已代理 `/api` → `127.0.0.1:8000`。

### 4. 测试

```powershell
cd backend
pytest
```

## 约定

- 代码注释 / docstring / 文档用中文，标识符用英文小写下划线。
- 一次只做 `docs/TASKS.md` 中状态为 doing 的任务。
- 数据模型与 API 契约以 `docs/ARCHITECTURE.md` 为准，偏离需人类确认。
