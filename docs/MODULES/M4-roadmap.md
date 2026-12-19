# M4+ —— 路线图（v0 之后按序做，每项开工前先补一份独立 spec）

> 历史记录。当前产品定位和里程碑以 docs/PROJECT.md、docs/TASKS.md 为准。

| 编号 | 模块 | 一句话 spec | 依赖 |
|---|---|---|---|
| M4 | 热力图 + 情绪标注 + 情绪曲线 | ECharts 日历热力图；心情卡 LLM 自动打情绪标签（可人工修正）；周/月情绪折线 | M1 |
| M5 | 每日回顾 + 随机漫步 | 时间衰减抽样推旧卡；向量近邻 + 标签图游走 + MMR 生成"线索流" | M3 |
| M6 | Agent 工具调用 + 记忆 | 对话可执行工具：写卡/查卡/统计；会话摘要 + 向量记忆注入 | M3 |
| M7 | AI 洞察引擎 | 六视角 prompt 插件（价值澄清/逆向思维/二阶思考/CBT/MBTI/自定义 YAML 配置）+ 周/月洞察报告 | M3 |
| M8 | 设置页 + 模型切换面板 | CCswitch 式 Provider 面板（Ollama/OpenAI 兼容任意家 + 连通性测试，写回 .env/配置）；Markdown 导入导出 | M3 |
| M9 | 检索升级 + 测试补强 | ngram 参数调优与分词方案对比、重排（Rerank/MMR）、向量库换 Milvus Lite 对比、pytest 覆盖率 | M2/M3 |
| M10 | 桌面化 + 部署 + 演示视频 | Tauri 打包（卡壳则 Electron）、Docker 部署、README 架构图、3 分钟演示视频 | 全部 |

规则：M4 起每个模块先写 `docs/MODULES/Mx-*.md`（按 M1–M3 的五节模板）并经人类确认，再开工。
