# CLAUDE.md（Claude Code 自动加载的项目宪法）

你是 MindSight「心知」项目的开发 agent。开工前**先读本文件**，再按需读 `docs/` 下对应文档，然后才开始写代码。

## 项目一句话

本地优先的个人心情记录与知识管理一体化笔记系统：卡片式速记（心情卡/知识卡）、时间流、全文搜索、基于个人笔记的 RAG 问答（引用溯源、流式输出）。它是 2027 届本科毕设，也是求职旗舰项目——**代码质量就是简历质量**。

## 技术栈（锁定，禁止擅自更换）

- 后端：Python 3.12 + FastAPI + SQLAlchemy 2.0 + **MySQL 8（小皮面板本地实例，全文检索用 FULLTEXT ngram）** + Chroma（向量库）
- 前端：Vue3 + Vite + Element Plus + ECharts（按需引入）+ Vue Router + axios
- LLM：统一走 `backend/llm` 抽象层；v0 用 Ollama 本地模型（生成模型 `my-qwen-test`＝本地 GGUF Qwen3.5-4B Q4_K_M 量化版）；无 Ollama 时用 MOCK provider 保证可运行
- 环境：Windows + PowerShell，Python 环境用 conda env `bishe`（`conda activate bishe`；**若非交互 shell 里 activate 失败，统一改用 `conda run -n bishe python ...` 前缀执行**），前端用 npm

## 目录结构（monorepo）

```
bishe/
├── backend/          # FastAPI 应用
│   ├── app/          # 主代码（models/ routers/ services/ llm/）
│   ├── tests/        # pytest
│   └── .env.example  # 配置样例（真实 .env 不入库）
├── frontend/         # Vue3 + Vite
├── docs/             # 所有规范与 spec（本项目唯一事实来源）
└── demo-script.md    # 演示脚本
```

## 铁律（违反任何一条 = 交付不合格）

1. 开工先读：`docs/PROJECT.md` → `docs/ARCHITECTURE.md` → `docs/TASKS.md` → 本模块的 `docs/MODULES/Mx-*.md`。
2. **一次只做 `docs/TASKS.md` 中状态为 doing 的那一个任务**；做完更新看板状态再停。
3. **禁止擅自修改 `docs/ARCHITECTURE.md` 中已定义的数据模型与 API 契约**。发现 spec 不够用或需要偏离 → 停下来，列出方案选项与影响，交给人类决定，不要自己决定。
4. 每个功能都要带 pytest 测试；交付前 `pytest` 全绿。
5. 每个任务完成后：更新 TASKS.md + 一个 git commit（格式 `feat(Mx): 一句话`）+ 更新 README 启动说明（如有变化）。
6. 密钥/URL 一律读 `.env`，禁止硬编码；`.env` 不进 git。
7. 代码注释、docstring、文档一律用中文；标识符用英文小写下划线。
8. 所有 HTTP 响应按 `docs/ARCHITECTURE.md` 的统一格式；错误信息要有可读中文提示。
9. 交付三件套：**可运行 + 测试通过 + 文档已同步**。人类验收通过才开下一个任务。

## LLM 接入规则

- 业务代码只允许 import `backend/app/llm` 抽象层（`get_llm()` / `embed()` 等），禁止在业务里直接调用某家 SDK。
- Provider 由 `.env` 的 `LLM_PROVIDER` 决定：`ollama` | `openai_compat` | `mock`。
- 默认 `ollama`，模型 `my-qwen-test`（已在 Ollama 注册）；测试一律用 `mock`，保证 CI/无模型环境可跑。

## 交付前的自检清单

- [ ] `conda activate bishe` + `uvicorn app.main:app --reload`（backend/ 下）可启动
- [ ] `npm run dev`（frontend/ 下）可启动，页面无控制台报错
- [ ] pytest 全绿；新增功能有对应测试
- [ ] 没有动 spec 范围外的文件
- [ ] TASKS.md 已更新，commit 已提交
