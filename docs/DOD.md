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

## 经历档案与 Agent 的专项验收

涉及分类时，用同时属于科研与项目的经历检查两个入口。涉及生成时，逐条核对个人贡献、团队结果和原始依据，检查缺失事实如何处理。涉及界面时，检查浅色、深色与键盘焦点。人工体验结果单独记入任务看板。

## 本地发布检查

在已安装依赖、MySQL 的 mindsight_test 可用时，从仓库根目录运行 .\verify.ps1 -Python D:\tool\anaconda\envs\bishe\python.exe。pytest 会重建测试库中的项目表。前端通过 Node 原生测试运行器验证响应流，再进行生产构建。真实模型、用户操作、故障恢复和数据迁移的实测范围另记于 PRODUCT_AUDIT.md。
