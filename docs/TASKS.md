# TASKS.md —— 任务看板

> agent 规则：一次只做 doing 中的任务；完成后把该行移到 done 并更新日期；spec 更新由人类负责。
> 人类规则：每个任务按 docs/DOD.md 验收，通过后在 done 行打 ✓。

| 状态 | 任务 | Spec | 依赖 | 开始 | 验收 |
|---|---|---|---|---|---|
| todo | M9 检索升级 + 测试补强 | 待写 spec | M2、M3 | | |
| todo | M10 桌面化 + 部署 + 演示视频 | 待写 spec | 全部 | | |
| done | M0 脚手架 | MODULES/M0-scaffold.md | — | 8/17 | 8/18 |
| done | M1 卡片与时间流 | MODULES/M1-cards.md | M0 | 8/19 | 9/6 |
| done | M2 全文搜索(ngram) | MODULES/M2-timeline-search.md | M1 | 10/24 | 待人工验收 |
| done | M3 RAG 问答(SSE+引用) | MODULES/M3-rag-qa.md | M1、M2 | 10/24 | 待人工验收 |
| done | M4 热力图+情绪标注+曲线 | MODULES/M4-stats-mood.md | M1 | 10/24 | 待人工验收 |
| done | M5 每日回顾+随机漫步 | MODULES/M5-review-stroll.md | M3 | 10/24 | 待人工验收 |
| done | M6 Agent 工具调用+会话摘要记忆 | MODULES/M6-agent.md | M3 | 10/24 | 待人工验收(真机 create_card/get_stats 已验证) |
| done | M7 AI 洞察引擎(六视角) | MODULES/M6..M7 见 docs/MODULES/ | M3 | 10/24 | 待人工验收(真机 cbt/friend 已验证) |
| done | M8 设置页+模型切换面板+导入导出 | MODULES/M8-settings.md | M3 | 10/24 | 待人工验收(真机三步探测全绿,页面评审 9/10) |
| done | 体验修复与设计升维(星网/纸纹/拖拽打标签) | docs/HANDOFF.md §设计 | — | 10/24 | 待人工验收 |
| done | 前端整体重设计(双主题) | 无独立 spec,设计 tokens 见 frontend/src/styles/ | M1 | 10/24 | 待人工验收 |
| done | 知识卡 Markdown 切换与 60 条长知识卡扩充 | 用户补充需求,另含开题 PPT 流程图/E-R 图 | M1、M3 | 10/26 | 10/27 |
| done | 经历档案首版与洞察三视角 | ARCHITECTURE.md 经历档案 | M1、M7 | 12/19 | 待人工验收 |
