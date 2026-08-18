# M2 —— 全文搜索与标签过滤

## 目标

中文友好的全文搜索（MySQL FULLTEXT ngram）+ 标签过滤 + 搜索页。

## 内容

- MySQL 8 FULLTEXT：对 `Card.content` 建全文索引 `FULLTEXT idx_content(content) WITH PARSER ngram`（ngram 默认二元切分，中文子串友好、无需分词库）
- 查询：`MATCH(content) AGAINST('关键词' IN NATURAL LANGUAGE MODE)`；注意 ngram 默认最小 token 为 2 字，单字词搜不到属预期（调 `ngram_token_size=1` 需重建索引，v0 不调）
- 写入同步：数据即存于 MySQL 表，创建/更新/删除由 service 层统一处理，天然一致
- API：GET /api/search?q=&tag=&page=&page_size=，返回卡片列表（v0 不返回高亮位置）
- 前端：搜索页（关键词输入 + 标签下拉 + 结果卡片列表，空关键词时显示全部按时间倒序）

## 验收标准

- [ ] pytest：中文关键词（如"心情"）命中含该词的卡片；标签过滤正确；组合查询正确；删除卡片后搜不到
- [ ] 前端搜索页操作流畅，结果点击可看详情

## 非目标

向量检索（M3）、检索融合重排（M9）、高亮定位（v1 可加）。

## 执行指令（直接粘贴给 Claude Code）

> 请先读 CLAUDE.md、docs/PROJECT.md、docs/ARCHITECTURE.md、docs/TASKS.md，然后执行 M2 全文搜索（docs/MODULES/M2-timeline-search.md）。M0、M1 已交付。全文检索用 MySQL FULLTEXT + ngram 解析器（见 ARCHITECTURE.md），禁止引入 ES/jieba。pytest 用独立测试库 mindsight_test。完成后按 CLAUDE.md 自检清单验收并更新 TASKS.md。
