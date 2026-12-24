# CLAUDE.md（Claude Code 自动加载的项目宪法）

你是 MindSight「心知」项目的开发 agent。开工前**先读本文件**，再按需读 `docs/` 下对应文档，然后才开始写代码。

## 项目一句话

本地优先的大学学习与实践经历档案系统，以长笔记、材料留档、经验归纳和有依据的个人贡献整理为核心。经历 Agent 是当前主线，评测随功能积累。当前里程碑见 docs/TASKS.md。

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

1. 开工先读 `docs/PROJECT.md` 和 `docs/TASKS.md`，再查 `docs/ARCHITECTURE.md` 及 `docs/MODULES/` 中与改动有关的章节。交接和审计材料按需查阅。
2. 按 TASKS.md 的当前方向连续推进。一次改动聚焦一条用户路径。
3. 兼容已有数据与调用方，新增契约同步到 ARCHITECTURE.md。不可逆操作、外传资料或付费调用先取得授权。
4. 验证改动影响的真实路径，已出现的故障补针对性回归。
5. 每个任务完成后：更新 TASKS.md + 一个 git commit（格式 `feat(Mx): 一句话`）+ 更新 README 启动说明（如有变化）。
6. 密钥/URL 一律读 `.env`，禁止硬编码；`.env` 不进 git。
7. 代码注释、docstring、文档一律用中文；标识符用英文小写下划线。
8. 所有 HTTP 响应按 `docs/ARCHITECTURE.md` 的统一格式；错误信息要有可读中文提示。
9. 记录已实现的能力和仍存在的限制，目标明确时继续功能开发。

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
