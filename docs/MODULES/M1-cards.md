# M1 —— 卡片与时间流

## 目标

心情卡/知识卡的创建、浏览、编辑、删除 + 标签多对多 + 时间流页面。

## 内容

- 数据模型：Card / Tag / CardTag / Link（Link 只建表，不写功能）
- API：POST/GET/PUT/DELETE /api/cards、GET /api/tags、GET /api/cards/{id}（契约见 ARCHITECTURE.md）
- 标签：创建卡片时 `tag_names` 自动去重并绑定；更新时同步重算
- 时间流：GET /api/cards 按 created_at 倒序分页（page/page_size，默认 20）
- 前端：录入页（类型切换：心情卡显示"情绪"输入框；标签输入用 el-tag 动态添加）、时间流页（卡片列表 + 分页加载更多）

## 验收标准

- [ ] pytest：CRUD 全路径、分页、标签绑定/去重/解绑
- [ ] 录一张心情卡 + 一张知识卡，时间流按时间倒序显示，标签正确
- [ ] 编辑与删除后列表即时反映

## 非目标

搜索（M2）、双链功能、富文本、图片。

## 执行指令（直接粘贴给 Claude Code）

> 请先读 CLAUDE.md、docs/PROJECT.md、docs/ARCHITECTURE.md、docs/TASKS.md，然后执行 M1 卡片与时间流（docs/MODULES/M1-cards.md）。M0 已交付。数据模型与 API 契约以 ARCHITECTURE.md 为准，禁止偏离。完成后按 CLAUDE.md 自检清单验收并更新 TASKS.md。
