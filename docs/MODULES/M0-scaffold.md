# M0 —— 脚手架（进行中）

## 目标

前后端空壳可启动、依赖锁定、健康检查打通、目录与文档就位。

## 内容

- backend：FastAPI 应用骨架（app/main.py、routers/health.py）、SQLAlchemy 引擎与 Session、.env 加载（python-dotenv）、`.env.example`、`.gitignore`
- frontend：Vite + Vue3 初始化，Element Plus + Vue Router + axios 装好，路由占位 4 页（每页一句标题即可），Vite dev 代理 `/api` → `127.0.0.1:8000`
- 根 README.md：启动步骤（conda 激活、装依赖、uvicorn、npm run dev）
- pytest 骨架：1 条 health 测试

## 验收标准

- [ ] `GET /api/health` 返回 `{"status":"ok"}`（curl 验证）
- [ ] 前端 4 个路由可切换，控制台无报错
- [ ] pytest 全绿
- [ ] 依赖清单可复现（backend：requirements.txt；frontend：package.json）

## 非目标

任何业务功能、数据表、页面内容。

## 执行指令（直接粘贴给 Claude Code）

> 请先读 CLAUDE.md、docs/PROJECT.md、docs/ARCHITECTURE.md、docs/TASKS.md，然后执行 M0 脚手架任务（docs/MODULES/M0-scaffold.md）。完成后按 CLAUDE.md 的自检清单验收并更新 TASKS.md。一次只做 M0。
