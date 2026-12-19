# MindSight「心知」

面向大学学习与实践的本地经历档案。按经历保存长笔记、源码位置和材料说明，选取原文整理经验与简历草稿。产品范围见 [PROJECT.md](docs/PROJECT.md)，阶段计划见 [TASKS.md](docs/TASKS.md)。

技术栈:FastAPI + SQLAlchemy 2.0 + MySQL 8(FULLTEXT ngram)+ Chroma;Vue3 + Vite + Element Plus + ECharts;LLM 走统一抽象层(默认 Ollama 本地模型,无 Ollama 时 MOCK 兜底)。

## 目录结构

```
backend/     # FastAPI 应用(app/models、routers、services、llm、constants、tests)
frontend/    # Vue3 + Vite(七页:今日/时间流/搜索/对话/漫步/洞察/设置)
docs/        # 所有规范与 spec(唯一事实来源)
```

## 启动步骤

### 1. 数据库(小皮面板 MySQL 8)

启动小皮面板里的 MySQL 8.0,并建库:

```sql
CREATE DATABASE mindsight DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
```

### 2. 后端

```powershell
conda activate bishe
cd backend
pip install -r requirements.txt
# 复制 .env.example 为 .env 并填写 DB_URL(真实密钥不入库)
uvicorn app.main:app --reload
```

访问 http://127.0.0.1:8000/docs 查看 API 文档,`GET /api/health` 返回 `{"status":"ok"}`。
启动时会自动建表并给 `card.content` 补 ngram 全文索引(幂等)。

### 3. 前端

```powershell
cd frontend
npm install
npm run dev
```

访问 http://127.0.0.1:5173,Vite 已代理 `/api` → `127.0.0.1:8000`。

### 4. 演示数据(可选)

```powershell
cd backend
python scripts/seed_demo.py --wipe   # 生成约两个月、200± 张真实感卡片并重建向量索引
python scripts/seed_long_knowledge.py --dry-run  # 先校验 60 张长 Markdown 知识卡
python scripts/seed_long_knowledge.py            # 幂等追加知识卡并同步 Chroma 索引
```

`seed_long_knowledge.py` 覆盖机器学习、深度学习、Agent 开发、自然语言处理、计算机视觉五个方向；重复执行会按一级标题跳过已存在内容。向量服务临时不可用时可加 `--skip-index`，只写入 MySQL。

### 5. 测试

```powershell
cd backend
pytest
```

## 页面一览

| 路由 | 页面 | 亮点 |
|---|---|---|
| / | 经历档案 | 长笔记、材料查找、带来源快照的经验与简历草稿 |
| /today | 今日 | 时段问候、快速录入(八色情绪色板 + AI 自动标注)、知识卡 Markdown/富文本预览切换、时间浪旧卡回顾 |
| /timeline | 时间流 | 按日分组、类型/标签过滤、无限滚动、行内编辑(玻璃模态) |
| /search | 搜索 | MySQL ngram 全文检索、关键词高亮、热门标签 |
| /chat | 对话 | RAG 流式回答、引用可点开卡片、Agent 工具(写卡/查卡/统计,⚙ 实时播报)、会话摘要记忆 |
| /stroll | 漫步 | MMR 多样化线索流,虚线主脊左右交错 |
| /insights | 洞察 | 日历热力图、14/30/90 天情绪曲线、连续记录天数、要点提炼、待办提取、关联发现 |
| /settings | 设置 | Provider 面板(Ollama/OpenAI兼容/Mock,先测后存,热生效)、Markdown 导入导出 |

知识卡正文以 Markdown 原文保存，录入和编辑时可在「Markdown / 富文本」之间切换，时间流卡片会安全渲染标题、列表、引用、代码、链接等常用格式。

双主题:左下角 ☀ / ◐ / ☾ 一键切换「纸墨·晨间手帐」浅色与「暗夜·星图」深色(星网画布:视差星点/流星/墨尘/纸纹),支持跟随系统并记忆偏好。侧栏标签可**拖拽到卡片上直接打标签**;心情卡不选情绪时由本地模型在后台自动标注(约 1 分钟,不阻塞录入)。

## 约定

- 代码注释 / docstring / 文档用中文,标识符用英文小写下划线。
- 一次只做 `docs/TASKS.md` 中状态为 doing 的任务。
- 数据模型与 API 契约以 `docs/ARCHITECTURE.md` 为准,偏离需人类确认。
