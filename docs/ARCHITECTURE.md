# ARCHITECTURE.md —— 架构与契约（唯一事实来源）

> 新旧调用方共享的契约在此维护。

## 当前入口与实现边界

首页为经历档案，使用 portfolio 表和 /api/portfolios 路由，详细字段与生成接口见末节。旧记录从 /today、/timeline、/search、/chat 进入，原 card 单分类与经历多分类分别保存。对话按会话范围分别读取经历档案或操作卡片。经历草稿通过独立接口生成。下列 v0 表格保留早期卡片链路的契约。

## 卡片链路架构

```text
Vue3 前端（录入/时间流/搜索/对话 4 页）
   │  HTTP / SSE（axios + fetch）
FastAPI 后端（routers → services → models）
   ├── MySQL 8（卡片/标签/双链，FULLTEXT ngram 全文索引）
   ├── Chroma PersistentClient（卡片向量）
   └── llm 抽象层（Ollama | openai_compat | mock，由 .env 决定）
```

## 数据模型（v0 只需要前 4 张表，其余 M4+ 再建）

| 表 | 字段（v0） | 说明 |
|---|---|---|
| Card | id, type('note'/'mood'), content, mood(可选), category(可选), created_at, updated_at | 心情卡/知识卡共用；mood 为心情卡情绪标签；category 为大学生活归档分类（course/competition/project/other） |
| Tag | id, name(unique) | 标签 |
| CardTag | card_id, tag_id | 多对多 |
| Link | id, from_card_id, to_card_id, note | 双链（v0 建表即可，功能 M4+） |
| Conversation / Message | （M3 建） | 会话与消息，Message 含 citations JSON |
| Setting / InsightReport | （M4+ 建） | 配置、洞察报告 |

## API 契约（v0）

统一前缀 `/api`；错误格式 `{"detail": "中文提示"}`；列表分页参数 `page`、`page_size`，返回 `{"items": [], "total": n}`。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | /api/health | `{"status":"ok"}` |
| POST | /api/cards | 创建卡片 `{type, content, mood?, category?, tag_names?[]}` |
| GET | /api/cards | 时间流分页（按 created_at 倒序；支持 `type` / `tag` / `category` 过滤） |
| GET | /api/cards/{id} | 详情 |
| PUT | /api/cards/{id} | 更新 |
| DELETE | /api/cards/{id} | 删除 |
| GET | /api/tags | 全部标签 |
| GET | /api/search?q=&tag= | 全文搜索（MySQL FULLTEXT ngram），支持标签过滤 |
| POST | /api/chat | 发起对话，返回 `{conversation_id, message_id}` |
| GET | /api/chat/{conversation_id}/stream | SSE 流式回答，消息结束带 `citations: [{card_id, content, score}]` |
| GET | /api/conversations | 会话列表 |
| GET | /api/experience/archive | 大学生活归档总览：各分类记录条数 |
| POST | /api/experience/condense | 经验凝结 `{category?, days?}` → `{summary, card_ids, card_count, llm_used}` |
| GET | /api/experience/condense?category=&days= | 同上，GET 版便于直接演示 |

## LLM 抽象层（backend/app/llm）

- `get_llm()`：返回统一接口 `chat(messages) -> iterator[str]`（流式）与 `chat_complete(messages) -> str`。
- `embed_texts(list[str]) -> list[list[float]]`：向量化。
- Provider：`ollama`（默认，模型 `my-qwen-test`＝本地 GGUF Qwen3.5-4B Q4_K_M 量化版，base_url=http://localhost:11434）；`openai_compat`（.env 配 base_url/api_key/model，以后接 DeepSeek/Qwen/GLM）；`mock`（固定回声，测试与无模型环境）。
- 配置全部来自 `.env`（键：LLM_PROVIDER / OLLAMA_BASE_URL / OLLAMA_MODEL / OPENAI_BASE_URL / OPENAI_API_KEY / OPENAI_MODEL）。

## 检索方案

- **全文**：MySQL 8 `FULLTEXT` 索引 + `ngram` 解析器（`WITH PARSER ngram`，默认二元切分，中文友好、无需分词库；`ngram_token_size` 可调）。对 `Card.content` 建全文索引，查询用 `MATCH ... AGAINST`。
- **向量**：Chroma PersistentClient（本地目录 `backend/chroma_data/`），collection `cards`；v0 embedding 用 Chroma 默认模型（零配置），M4 升级 Ollama bge-m3。
- v0 两者独立，不做融合重排（M9 引入）。

## RAG 问答链路（M3）

```
用户提问 → 向量检索 Top-K 卡片 → 组装 prompt（编号引用 + 无命中兜底话术）
→ LLM 流式生成 → SSE 逐段下发 → 结束帧携带 citations JSON → 前端渲染引用角标
```

## 前端页面（v0）

| 路由 | 页面 | 依赖组件 |
|---|---|---|
| /today | 录入页（心情卡/知识卡切换、标签输入） | Element Plus Form/Input/Tag |
| /timeline | 时间流（卡片列表、分页） | el-card |
| /search | 搜索页（关键词 + 标签过滤） | el-input + el-select |
| /chat | 对话页（会话列表 + 流式气泡 + 引用角标） | 自研消息列表 |

## 环境与启动

- 数据库：小皮面板（phpStudy）启动 MySQL 8；建库 `mindsight`（utf8mb4）；连接串放 `.env`：`DB_URL=mysql+pymysql://root:密码@127.0.0.1:3306/mindsight?charset=utf8mb4`
- 后端：`conda activate bishe` → `cd backend` → `uvicorn app.main:app --reload`（默认 http://127.0.0.1:8000，/docs 可见 API 文档）
- 前端：`cd frontend` → `npm run dev`（Vite 代理 /api → 127.0.0.1:8000）
- `chroma_data/` 目录与 `.env` 加入 .gitignore

## 经历档案

首页 / 展示按最近编辑排序的经历，原速记页移至 /today。portfolio 独立存储标题、多选分类（course、competition、project、research、other）、概况、带 UUID 的长笔记或材料、已保存的草稿和版本号。材料保存位置与说明。旧 card 接口和数据保留。

GET /api/portfolios 返回目录，POST 创建；GET /api/portfolios/{id} 返回详情，PUT 携带 revision 原子保存，版本冲突返回 409。POST /api/portfolios/{id}/draft 接受 revision、source_id、purpose（review 或 resume），取指定来源正文前 8000 字生成候选表述。返回文本和来源，由用户核实并保存。

M10 在 portfolio 增加可空 JSON 列 candidates。每条候选表述保存可编辑文本、用途、来源条目 UUID、生成时标题、正文快照（最多 8000 字）和档案版本。档案 ID 由所属记录确定。旧客户端未提交 candidates 时保留已有候选。旧 draft 为独立自由文本。档案内查找使用当前已载入条目的标题、内容和位置，无额外 API 请求。

## M11 经历对话

### 学习与竞赛资料整理（首条路径）

经历编辑页可从目录检索结果和已有来源中选择最多四份片段，输入任务并生成可编辑草稿。POST /api/portfolios/{id}/organize 接受档案 revision、question 和 sources（与经历条目同结构）；版本冲突返回 409，重复来源返回 422。接口将每份正文前 3000 字交给所选模型，返回现有 Candidate 结构及来源快照，不写档案。服务检查每段引用编号存在且属于本轮来源，但不能验证归属或引用语义。用户核对后将草稿与新材料加入编辑区，再通过原有版本检查保存。

问题、选中片段、最近一次查找结果与草稿暂存在当前浏览器 localStorage，用户可清空；浏览器存储不可用时页面提示。文件句柄不持久化，重新查找需重新选择目录。选材及生成前要求用户确认内容可发送到当前模型。目录选材最多进行两轮：第一轮最多读取两份文件，第二轮将已读片段交给模型，从剩余候选中再选最多两份；每次读取的路径及结果在页面记录，部分结果在中断后保留。尚无跨设备恢复或完整的任务事件日志。

POST /api/chat 可带 portfolio_id 创建档案会话。会话持久保存档案范围，后续追问沿用该范围。原对话继续使用卡片检索与工具。经历对话先列当前档案目录，由模型选取来源，在必要时补查技术材料，再将读取片段交给模型形成回答。SSE tool 帧显示查找轨迹，done 和历史消息的 citations 保留档案、来源 UUID、版本、标题与实际引用片段。档案对话只读。

### 目录取材与本人补记

经历编辑页通过 POST /api/portfolios/{id}/inspect-folder 提交问题及至多 120 个相对路径。模型结合已存档的概况与笔记选择至多四个编号和正文关键词，浏览器在本次选定的目录中读取片段。页面展示读取轨迹，由用户决定哪些片段保存进经历，再带着问题进入对话。

本机页面可通过 POST /api/materials/text?fmt=pdf|docx|pptx 发送单份文档的二进制内容，服务在内存中提取带页码、正文段落序号或幻灯片序号的文字。单份最大 32 MiB。浏览器选择匹配片段，沿用材料条目保存。扫描图片、密码保护的 PDF、旧式 DOC/PPT 和压缩包内文件需要先自行转换或解压。

学习资料页汇总经历中的笔记和材料，按经历或正文筛选，并以经历编号和来源编号跳回原文。课程使用已有经历分类，新建课程预选 course，可以再选择其他分类。Notebook 在浏览器中读取代码和 Markdown 单元格，保存选中片段时保留单元格编号。文件路径和选中的文字快照保存在材料条目中，原文件不随档案保存。课程对话沿用经历范围和来源快照。

经历对话里的本人发言可以通过 POST /api/conversations/{id}/messages/{message_id}/note 收入所属经历。服务端核对会话和消息归属，用消息身份生成稳定来源编号，更新时检查档案版本。后续对话可引用该条原文。

### 兼容模型的经历问答

设置中的 OpenAI 兼容模式通过 Chat Completions 的非流式工具调用选择档案项，并用第二次文本生成形成回答。普通卡片对话通过工具调用编号传回工具结果。建卡动作在事务中锁定会话，按用户消息和建卡顺序记录参数及结果，同动作重试复用结果，参数不一致时报错。事务涉及的旧数据库表必须为 InnoDB。动作记录保存在该用户消息的 citations 字段，随结构化备份保留。配置入口沿用 Base URL、模型名和 API Key。

设置里的兼容测试使用独立配置和合成样本，不临时切换服务中的模型。生成与档案选材分别探测；卡片向量化另列结果，向量化失败不影响经历问答。已经用本机模拟兼容接口验证选材、生成、保存及回读。各供应商的真实模型能力还须使用其配置独立验证。

兼容测试还使用合成工具值检查工具调用编号及工具结果回传，再单独检查流式输出。探测涉及多次模型请求；流式输出必须正常结束。工具回传探测检查模型是否复述预设值，结果取决于模型行为，不代表所有任务的工具调用都可靠。

普通对话的工具执行摘要随所属用户消息保存，在会话历史中返回 tools。成功建卡的记录与卡片在同一事务提交；只读工具及失败信息在工具返回后单独保存。原有历史消息没有记录时显示为空，断线前已提交的建卡记录可重新打开查看。

草稿接口保留 source_id，可携带最多三个 additional_source_ids。单来源沿用前 8000 字，多来源每份最多取前 3000 字，以选择顺序编号。候选表述保留首份依据及 additional_sources 中的其他快照。多来源生成检查各段落的引用编号，个人归属仍需对照原文核实。

真实竞赛草稿曾把源码注释扩写为本人实现。多来源简历现在只将选中笔记交给模型撰写正文，所选工程材料由程序附为编号依据。仅选择工程材料时提示补选分工笔记。复盘可同时使用所有所选原文。
