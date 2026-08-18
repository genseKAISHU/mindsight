# DOD.md —— Definition of Done（人类验收模板）

每个任务交付后，owner（人类）逐项打勾，全绿才算 done。任何一项不过 → 打回给 agent，附上具体原因。

## 可运行

- [ ] 后端：`conda activate bishe` → `cd backend` → `uvicorn app.main:app --reload` 一次启动成功
- [ ] 前端：`cd frontend` → `npm run dev` 一次启动成功，控制台无报错
- [ ] 按 `demo-script.md` 对应段落走一遍，无卡顿

## 质量

- [ ] pytest 全绿；本模块新增功能有对应测试（不只测 happy path）
- [ ] 没有修改 spec 范围外的文件（git status 核对）
- [ ] 数据模型与 API 与 ARCHITECTURE.md 一致（不一致则先确认是否更新了文档）

## 我懂了（最重要的一条）

- [ ] 我能不看文档，三句话讲清：这段代码做什么 / 为什么这么设计 / 哪里最可能出问题
- [ ] 我能回答三个"为什么"：为什么选这个库 / 为什么这个字段放这张表 / 为什么这个接口这样设计

> 过不了"我懂了"，代码再漂亮也不算交付——面试官问的就是这三条。
