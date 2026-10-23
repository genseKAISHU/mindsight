# M6 —— Agent 工具调用 + 会话摘要记忆

> 状态:已完成(2026-10-24 深夜交付)。本文档为交付后补记 spec。

## 目标

把对话从"只能回答"升级为"能动手":AI 可以在对话中写卡片、检索卡片、读统计;长对话自动压缩成滚动摘要,作为记忆注入后续回答。

## 架构

```
用户提问 → RAG 向量检索(注入笔记片段) + 会话摘要注入
        → LLM 工具循环(最多 4 轮, /api/chat stream:false + tools)
           ├─ create_card  → card_service.create_card(独立短会话;心情卡后台异步情绪标注)
           ├─ search_cards → search_service(全文检索 top5)
           └─ get_stats    → stats_service.summary
        → 工具执行经 SSE tool 帧实时播报 {"type":"tool","name","summary"}
        → 最终回答分片成 delta 帧 → done 帧(citations) → 落库
        → 后台线程: 消息 ≥6 条时 LLM 压缩会话摘要(conversation.summary)
```

## 关键决策

- **非流式工具轮**:工具循环用 `chat_raw`(stream:false)保证 tool_calls 完整;最终回答切 24 字符片段下发,保留打字机手感。
- **降级路径**:provider 不支持工具(`supports_tools=False`,如 mock)自动退回 M3 纯流式,功能不中断。
- **参数兼容**:Ollama 新版把 `function.arguments` 直接返回 dict(旧版是 JSON 字符串),`_parse_tool_args` 两者都吃。
- **空回答兜底**:模型偶发在工具轮后输出空 content——剥掉工具轮消息再纯文本补问一次。
- **摘要记忆**:REPEATABLE-READ 教训之下,摘要线程用独立短会话;摘要失败静默。

## API 变化

无新路由;`GET /api/chat/{cid}/stream` 的 SSE 流新增 `tool` 帧(向后兼容,旧前端忽略即可)。
数据模型:`conversation` 表新增 `summary TEXT NULL`(lifespan 幂等 ALTER)。

## 前端

- 流式区与历史消息中渲染"工具播报小签"(⚙ 旋转图标 + 中文摘要,如「已写入卡片 #272」)。
- 中断守卫:切换会话/新建对话时 AbortController 打断流,done 回调只落当前停留的会话。

## 测试

`tests/test_agent.py`(7 例):三工具直测、未知工具、mock 降级 SSE、摘要生成与读取。
