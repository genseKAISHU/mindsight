# AGENTS.md（opencode 等工具的规则入口）

本项目的全部开发规则以 **CLAUDE.md 为唯一事实来源**。开工前请依次阅读：

1. `CLAUDE.md`（项目宪法：技术栈、目录、铁律、LLM 接入规则、自检清单）
2. `docs/PROJECT.md` → `docs/ARCHITECTURE.md` → `docs/TASKS.md`
3. 当前任务的 `docs/MODULES/Mx-*.md`

必须遵守与 CLAUDE.md 相同的铁律，重点重申：

- 一次只做 `docs/TASKS.md` 中状态为 doing 的那一个任务
- 禁止擅自修改 `docs/ARCHITECTURE.md` 中已定义的数据模型与 API 契约，偏离 spec 必须停下交人类决定
- 每个功能带 pytest 测试，交付前全绿
- 交付三件套：可运行 + 测试通过 + 文档已同步；更新 TASKS.md 并提交 commit
- Python 环境用 conda env `bishe`；非交互 shell 激活失败时用 `conda run -n bishe python ...` 前缀
- 数据库为 MySQL 8（小皮面板本地实例），全文检索 FULLTEXT ngram
