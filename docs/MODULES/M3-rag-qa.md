# M3 —— RAG 问答（含引用溯源与流式）

## 目标

基于个人卡片的 AI 问答：向量检索 → 引用注入 → SSE 流式回答 → 对话页。

## 内容

- llm 抽象层：`backend/app/llm`（get_llm / chat 流式 / embed_texts；Provider：ollama、openai_compat、mock，.env 配置）——本模块落地
- 向量管线：卡片创建/更新时 embedding 写入 Chroma collection `cards`（v0 用 Chroma 默认 embedding）；删除时同步移除
- 检索服务：Top-K（默认 4）+ 相似度阈值；命中不足时触发"无命中兜底"话术
- 会话模型：Conversation / Message（Message 存 role、content、citations JSON）
- API：POST /api/chat（建会话，返回 ids）、GET /api/chat/{id}/stream（SSE：先发回答 token 流，结束帧 `event: citations` 带 `[{card_id, content, score}]`）、GET /api/conversations
- Prompt 模板：系统提示（你是"心知"笔记助手，只能依据引用内容回答）+ 引用编号 `[1][2]` 约定 + 无引用时明确说"你的笔记里没有相关信息"
- 前端对话页：会话列表、气泡流式渲染（fetch + ReadableStream 解析 SSE）、引用角标悬浮显示原文

## 验收标准

- [ ] pytest：mock provider 下链路全通（引用编号正确、无命中兜底、流式分块、citations 结构正确）
- [ ] 真实 Ollama（`my-qwen-test`）下录 3–5 张卡后提问，回答带引用且内容与卡片相关
- [ ] 前端对话页流式滚动、引用角标可点开原文
- [ ] 无 Ollama 环境时切 LLM_PROVIDER=mock 全流程仍可演示

## 非目标

Agent 工具调用与记忆（M6）、重排（M4）、云端模型（已预留 openai_compat 配置，不实接）。

## 执行指令（直接粘贴给 Claude Code）

> 请先读 CLAUDE.md、docs/PROJECT.md、docs/ARCHITECTURE.md、docs/TASKS.md，然后执行 M3 RAG 问答（docs/MODULES/M3-rag-qa.md）。M0–M2 已交付。llm 抽象层与 SSE 契约以 ARCHITECTURE.md 为准。测试必须全用 mock provider；真实 Ollama 只做人工演示验证。完成后按 CLAUDE.md 自检清单验收并更新 TASKS.md。
