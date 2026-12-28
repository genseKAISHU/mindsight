# ARCHITECTURE.md —— 架构与契约（唯一事实来源）

> 新旧调用方共享的契约在此维护。

## 当前入口与实现边界

首页为经历档案，使用 portfolio 表和 /api/portfolios 路由，详细字段与生成接口见末节。旧记录从 /today、/timeline、/search、/chat 进入，原 card 单分类与经历多分类分别保存。对话按会话范围分别读取经历档案或操作卡片。经历草稿通过独立接口生成。下列 v0 表格保留早期卡片链路的契约。

## 卡片链路架构

```text
Vue3 前端（录入、时间流、搜索和对话）
   │  HTTP / SSE（axios + fetch）
FastAPI 后端（routers → services → models）
   ├── MySQL 8（卡片/标签/双链，FULLTEXT ngram 全文索引）
   ├── Chroma PersistentClient（卡片向量）
   └── llm 抽象层（Ollama | openai_compat | mock，由 .env 决定）
```

## 卡片链路数据模型

| 表 | 主要字段 | 说明 |
|---|---|---|
| Card | id, type('note'/'mood'), content, mood(可选), category(可选), created_at, updated_at | 心情卡/知识卡共用；mood 为心情卡情绪标签；category 为大学生活归档分类（course/competition/project/other） |
| Tag | id, name(unique) | 标签 |
| CardTag | card_id, tag_id | 多对多 |
| Link | id, from_card_id, to_card_id, note | 双链（v0 建表即可，功能 M4+） |
| Conversation / Message | （M3 建） | 会话与消息，Message 含 citations JSON |
| Setting / InsightReport | （M4+ 建） | 配置、洞察报告 |

## 通用约定与卡片链路接口

业务接口统一使用 `/api` 前缀。显式业务错误通常返回 `{"detail": "中文提示"}`，请求校验错误沿用 FastAPI 的 422 结构。分页接口使用 `page`、`page_size`，返回 `{"items": [], "total": n}`。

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
- Provider 类型为 `ollama`、`openai_compat` 和 `mock`。默认使用 Ollama。OpenAI 兼容接口需要配置地址、密钥和模型名，能力随服务商和模型而异。Mock 提供固定回声，供测试和无模型环境主动选用。
- 配置全部来自 `.env`（键：LLM_PROVIDER / OLLAMA_BASE_URL / OLLAMA_MODEL / OPENAI_BASE_URL / OPENAI_API_KEY / OPENAI_MODEL）。

## 检索方案

- **全文**：MySQL 8 `FULLTEXT` 索引 + `ngram` 解析器（`WITH PARSER ngram`，默认二元切分，中文友好、无需分词库；`ngram_token_size` 可调）。对 `Card.content` 建全文索引，查询用 `MATCH ... AGAINST`。
- **向量**：卡片向量由 `app.llm.embed_texts` 生成，Chroma 保存及查询。Ollama 的默认向量模型为 `bge-m3`。卡片搜索页和卡片向量问答分别使用全文和向量检索。

## RAG 问答链路（M3）

```
用户提问 → 向量检索 Top-K 卡片 → 组装 prompt（编号引用 + 无命中兜底话术）
→ LLM 流式生成 → SSE 逐段下发 → 结束帧携带 citations JSON → 前端渲染引用角标
```

页面入口与启动步骤见 [README](../README.md)，备份与恢复见 [本机运维](BOOTSTRAP.md)。

## 本机结构化备份

`POST /api/settings/backup/download` 返回完整的 JSON v2 下载。v2 新增档案的最近移除记录，读取 v1 时按空列表恢复。`POST /api/settings/backup/check` 上传 JSON 字节（`application/octet-stream`），只返回版本、生成时间、各表数量、活动材料迁移清单和文件指纹。`POST /api/settings/backup/restore?database=...&fingerprint=...` 重新接收同一文件，校验指纹后恢复，返回目标库与实际数量。网页文件上限为 64 MiB。接口使用 `X-MindSight-Local: backup`，检查本机连接、Host 及请求来源。Vite 对这一组接口保留原 Host。运行时仅面向回环，不能将备份路由转发到公开网关。

网页与命令行从现有连接配置派生独立的本机恢复库，拒绝当前库。每个恢复库持有独占锁，检查目标为空和表为 InnoDB，再在同一事务写入并核对数量。建表发生在写入事务之前，失败后可能留下空表。恢复读写不修改当前应用配置或向量库。

## 经历档案

首页 / 展示按最近编辑排序的经历，原速记页移至 /today。portfolio 独立存储标题、多选分类（course、competition、project、research、other）、概况、带 UUID 的长笔记或材料、已保存的草稿和版本号。材料保存位置与说明。旧 card 接口和数据保留。

GET /api/portfolios 返回目录，POST 创建；GET /api/portfolios/{id} 返回详情，PUT 携带 revision 原子保存，版本冲突返回 409。POST /api/portfolios/{id}/draft 接受 revision、source_id、purpose（review 或 resume），取指定来源正文前 8000 字生成候选表述。返回文本和来源，由用户核实并保存。

M10 在 portfolio 增加可空 JSON 列 candidates。每条候选表述保存可编辑文本、用途、来源条目 UUID、生成时标题、正文快照（最多 8000 字）和档案版本。档案 ID 由所属记录确定。旧客户端未提交 candidates 时保留已有候选。旧 draft 为独立自由文本。档案内查找使用当前已载入条目的标题、内容和位置，无额外 API 请求。

`POST /api/portfolios/{id}/markdown` 按已保存的 `revision` 和用户选择的概况、来源 UUID、候选序号、手写草稿与路径选项生成 `{markdown}`。版本过期返回 409。浏览器下载前再次核对文本与预览一致。草稿带其存档依据；路径选项默认关闭，只处理单独登记的位置和可识别的摘录位置行，其他正文按原文保留。此接口只读，无模型调用。

`POST /api/portfolios/{id}/entries/{source_id}/remove` 和 `/restore` 接受 `{revision}`，在同一个条件更新里修改活动条目、最近移除记录和档案版本。整份 PUT 省略旧条目时也保存原记录；已移除 UUID 只能通过恢复操作回到活动列表。`GET .../entries/{source_id}/status` 返回 `active`、`removed` 或 `missing`，供旧对话显示来源位置。恢复使用原 UUID 和完整条目，历史引用和其他笔记的后续编辑继续保留。最近移除容量为每档案 8 MiB；超限拒绝本次移除。

`PATCH /api/portfolios/{id}/source-locations` 接受 `revision` 和 `changes`，后者是材料 UUID 到 `{root, path}` 的映射，单次最多 500 条。路径是浏览器所选目录名称和文件相对路径，拒绝 `..`、驱动器名及反斜杠。仅更新已登记文件位置的本档案材料，在 `entries` JSON 保存可选的 `current_location`。旧位置、UUID、摘录和历史引用均保留。常规档案保存会保留旧位置未变的定位记录。备份沿用已有格式，当前定位随条目恢复；再次读取原件需要重新选择目录。

## M11 经历对话

普通提问可传 `calendar_mcp: true`，默认关闭。该授权随用户提问保存，重试沿用；仅在允许普通对话工具时生效。应用使用固定的本机 Python 服务，经 MCP stdio 初始化和发现工具，仅将只读的 `calendar_lookup` 加入该轮声明与执行白名单。工具仅对指定日期做日历换算。运行步骤保存实际传出的参数和收到的结果，耗时包含该次 stdio 连接、握手、调用及关闭。每次调用的连接限时 15 秒。

### 学习与竞赛资料整理（首条路径）

经历编辑页可从目录检索结果和已有来源中选择最多四份片段，输入任务并生成可编辑草稿。POST /api/portfolios/{id}/organize 接受档案 revision、question 和 sources（与经历条目同结构）；版本冲突返回 409，重复来源返回 422。接口将每份正文前 3000 字交给所选模型，返回现有 Candidate 结构及来源快照，不写档案。服务检查每段引用编号存在且属于本轮来源，但不能验证归属或引用语义。用户核对后将草稿与新材料加入编辑区，再通过原有版本检查保存。

问题、选中片段、最近一次查找结果与草稿暂存在当前浏览器 localStorage，用户可清空；浏览器存储不可用时页面提示。文件句柄不持久化，重新查找需重新选择目录。选材及生成前要求用户确认内容可发送到当前模型。目录选材最多进行两轮：第一轮最多读取两份文件，第二轮将已读片段交给模型，从剩余候选中再选最多两份；每次读取的路径及结果在页面记录，部分结果在中断后保留。尚无跨设备恢复或完整的任务事件日志。

POST /api/chat 可带 portfolio_id 创建档案会话。会话持久保存档案范围，后续追问沿用该范围。原对话继续使用卡片检索与工具。经历对话先列当前档案目录，由模型选取来源，在必要时补查技术材料，再将读取片段交给模型形成回答。SSE tool 帧显示查找轨迹，done 和历史消息的 citations 保留档案、来源 UUID、版本、标题与实际引用片段。档案对话只读。

### 经历对话的失败与重试

经历提问的 `POST /api/chat` 同时创建首轮尝试并返回 `attempt_id`。客户端请求 `GET /api/chat/{conversation_id}/stream?question_id=…&attempt_id=…`，服务在锁住会话时认领指定待执行记录。未带编号的旧调用仍可认领已排队的首轮。重复连接得到 `state` 帧，客户端重新读会话详情。`GET /api/conversations/{id}` 只返回结果，用户消息通过独立的 `attempts` 字段提供历次状态、阶段、失败原因、时间、版本、模型和最多四份已读摘录。

`POST /api/conversations/{id}/messages/{message_id}/retry` 带上 `previous_attempt_id`，只能为会话最后一条未成功提问排队。档案版本、模型或服务地址变化时返回 `confirmation`，带上显示过的 `confirmed_context` 才能按新配置排队。执行前再核对版本和模型设置，执行中使用固定配置。首轮及先前失败只读。每份提交给生成的摘录先保存，正式答案与成功状态在一次事务提交。晚到的结果不能写入已有终态或被后续问题替代的尝试。

尝试数据随用户消息备份，沿用现有表和备份格式。恢复中的待执行或运行中记录转为中断。正常连接关闭可记录中断；若来不及写入，待执行 60 秒、运行 10 分钟失效并可手动重试。旧会话缺少的执行详情保留为未知。已读摘录沿用来源 UUID，可以对照档案当前版本并标识摘录更新或条目移除。

### 档案内的定向补查与对比回答

学习率最优值与基线对比、课堂例题与提交代码筛选规则对比，首轮沿用模型选材。服务核对已读证据，缺项时只在本档案已登记的摘录中做一轮补查，每次最多四份正文快照。尝试的 `evidence_check` 记录触发补查的缺项、补到的来源 UUID 和剩余缺项；与正文快照一同保存在会话历史。材料已齐时 `requested` 为空，前端只显示读过的来源。

数值对比读取可识别的 CSV 或 Markdown 结果表，核对指标和评估口径，同一材料内的对照或明确同数据集、同划分的跨表数值才能相减。规则对比从可识别的课堂摘录和 Scala 提交片段提取对象、门槛、排序、截断。两类已识别问题都直接从可核对的条目组织答复，缺项留在答复中。无需再请求模型润色或修正，避免已提取的关键条件丢失。其余问答沿用现有路径。

### 目录取材与本人补记

POST /api/portfolios/{id}/inspect-folder 接受问题、最多 120 个候选相对路径、可选的 `observed`（最多四条已读路径与片段）和 `limit`（1–4，默认 4）。接口只返回当前候选表内的编号和关键词，文件由浏览器读取。当前页面每轮传入 `limit: 2`，补查时提交已读片段和剩余候选。

本机页面可通过 POST /api/materials/text?fmt=pdf|docx|pptx 发送单份文档的二进制内容，服务在内存中提取带页码、正文段落序号或幻灯片序号的文字。单份最大 32 MiB。浏览器选择匹配片段，沿用材料条目保存。扫描图片、密码保护的 PDF、旧式 DOC/PPT 和压缩包内文件需要先自行转换或解压。

学习资料页汇总经历中的笔记和材料，按经历或正文筛选，并以经历编号和来源编号跳回原文。课程使用已有经历分类，新建课程预选 course，可以再选择其他分类。Notebook 在浏览器中读取代码和 Markdown 单元格，保存选中片段时保留单元格编号。文件路径和选中的文字快照保存在材料条目中，原文件不随档案保存。课程对话沿用经历范围和来源快照。

经历对话里的本人发言可以通过 POST /api/conversations/{id}/messages/{message_id}/note 收入所属经历。服务端核对会话和消息归属，用消息身份生成稳定来源编号，更新时检查档案版本。后续对话可引用该条原文。

### 兼容模型的经历问答

设置中的 OpenAI 兼容模式通过 Chat Completions 的非流式工具调用选择档案项，并用第二次文本生成形成回答。普通卡片对话通过工具调用编号传回工具结果。建卡动作在事务中锁定会话，按用户消息和建卡顺序记录参数及结果，同动作重试复用结果，参数不一致时报错。事务涉及的旧数据库表必须为 InnoDB。动作记录保存在该用户消息的 citations 字段，随结构化备份保留。配置入口沿用 Base URL、模型名和 API Key。

设置里的兼容测试使用独立配置和合成样本，不临时切换服务中的模型。生成与档案选材分别探测；卡片向量化另列结果，向量化失败不影响经历问答。已经用本机模拟兼容接口验证选材、生成、保存及回读。各供应商的真实模型能力还须使用其配置独立验证。

兼容测试还使用合成工具值检查工具调用编号及工具结果回传，再单独检查流式输出。探测涉及多次模型请求；流式输出必须正常结束。工具回传探测检查模型是否复述预设值，结果取决于模型行为，不代表所有任务的工具调用都可靠。

普通对话的工具执行摘要随所属用户消息保存，在会话历史中返回 tools。成功建卡的记录与卡片在同一事务提交；只读工具及失败信息在工具返回后单独保存。原有历史消息没有记录时显示为空，断线前已提交的建卡记录可重新打开查看。

普通提问在 `POST /api/chat` 时保存本轮 `tool_mode`。默认 `read` 可检索速记、查看统计，`write` 另可新建速记，`chat` 仅使用会话上下文，跳过向量检索和整个工具循环。模型只收到获准的工具声明；执行前检查工具名，建卡事务再次读取该提问的权限。重试复用已保存的选择，流连接不能升级权限。新前端用 `question_id` 绑定普通提问，过期连接返回 `state`。旧消息没有权限记录时历史返回空值，待答或重试按只读运行。档案与附件提问显式混入普通工具权限返回 422。

普通、附件及档案对话的用户消息通过 `runs` 返回前台执行记录，旧消息返回空列表。工具和结束帧可携带本次 `run` 快照。重试有独立运行编号。同一轮的模型与工具步骤按开始顺序展示，工具内部的模型耗时可能与工具耗时重叠。总耗时用服务端单调时钟单独测量。后台摘要、进入对话流前的目录扫描与选材不计入。

`GET /api/chat/local-models` 从已配置的回环 Ollama 服务读取已安装名称及能力，云端条目和向量模型不可选作生成模型。普通、档案、材料提问可附 `local_model: {model, think}`，其中 `think` 为 null、true 或 false。null 省略推理请求参数，沿用所选模型默认行为。用户选择随提问持久化，重试沿用，下一条默认按全局配置。目录选材也传入同一选择，清单提问保存该选择。后端在提交及运行阶段核实可用性；模型缺失不会自动改用其他供应商。

Ollama 生成步骤另记 `requested_model`、`reported_model`、请求的 `think` 和回包是否含非空思考段 `thinking_output`。历史回看仅展示这些元数据，不保存思考段正文。单轮选择不改变全局设置和嵌入模型名。

模型请求分别标为生成或向量化，记录请求模型名，有回包模型名时优先采用回包。Ollama 使用接口报告的 prompt_eval_count 与 eval_count。兼容接口读取已返回的 usage。缺失计数保留空值；任一相关请求缺少计数时，对应方向的总量显示「未完整返回」。向量化的输出 token 显示「不适用」。仅标记进度的事件不填执行时长。服务中断时上次已保存的阶段快照仍可查看。

草稿接口保留 source_id，可携带最多三个 additional_source_ids。单来源沿用前 8000 字，多来源每份最多取前 3000 字，以选择顺序编号。候选表述保留首份依据及 additional_sources 中的其他快照。多来源生成检查各段落的引用编号，个人归属仍需对照原文核实。

真实竞赛草稿曾把源码注释扩写为本人实现。多来源简历现在只将选中笔记交给模型撰写正文，所选工程材料由程序附为编号依据。仅选择工程材料时提示补选分工笔记。复盘可同时使用所有所选原文。


### 会话材料范围

POST /api/chat 可携带本轮 materials（1–4 份，每份含 UUID、名称、最多 32000 字符的正文及截断标记）。服务端将快照与用户提问一起保存，允许空白对话使用。此路径只用传入材料，不拼会话历史，不进入全局检索。已使用材料的会话再次提问须显式选材。历史返回 materials、attempts 及各自的 events、sources。附件会话仅允许本机 Ollama 或模拟模型。

停止请求绑定会话、消息与尝试编号；停止和保存答案共用会话锁。重试读取原快照并追加记录，模型配置变化沿用确认流程。会话材料通过用户消息 JSON 随本机数据库备份；显式入档复制快照，删除材料会话不改变独立档案条目。


材料复盘在同一提问中附加 task（skill 为 material_review，version 为 1，primary_id 必须属于已选材料），其余选定来源为对照。工具按实际读到的行划出最多五行的片段。模型选择片段编号，应用将其解析为来源编号和起止行。每项至少一处依据；有依据、有出入须覆盖双方。格式或引用错误沿用尝试失败路径；成功草稿和回答在同一事务生成。自由问答无需 task。

每个成功尝试可保存 draft 的 original、rows、revision。PUT .../attempts/{aid}/review 仅接受修订文字、判断与收录状态，服务端沿用原出处并校验版本。GET .../review/preview 与 POST .../review/archive/{pid} 使用同一版本和笔记渲染；每次尝试在同一档案只生成一条笔记，既有不同内容返回冲突。三个接口均以 /api/conversations/{cid}/messages/{mid} 为前缀。

### 会话内置复盘任务 v1

`GET /api/chat-skills` 给出任务标识、版本、最低材料数、主次角色和默认问题。发送时只提交任务标识、版本、主材料 UUID 及勾选的材料快照。后端检查支持的版本、主材料归属和数量（最多四份），复用会话内已有的尝试、已读记录、停止与重试协议。旧 material_review v1 任务仍按其原契约解释。

contribution_review v1 将主材料作为工程证据，其他材料由用户指定为分工记录。本地模型在实际读到的工程行号中选择一行，返回额外作者字段、无效行号或格式错误会使该次尝试失败。工程条目的初始归属固定为待确认；系统按原文列出分工并只对直接陈述做初步分类，不跨条目推导函数作者。行号相对于本轮上传文本。草稿沿用最多八条和已读窗口限制，不表示整份文件已经审完。对含糊、冲突或复杂句的语义仍需人工核认。

草稿保留 original、当前 rows 与 revision。贡献条目的 owner 和 supplement 分别记录归属与本人补充。把原稿改为另一项确定归属，或改写有归属的表述时，服务端要求填写本人依据。提交旧 revision 返回冲突。笔记只取勾选的修订条目，并附原出处与本人补充；同一尝试重复存入同一目标时沿用同一个笔记标识。

### 空白对话的目录选材

目录句柄留在浏览器。发送问题后，浏览器先排除不支持格式、超限文件与依赖目录，再从根开始，只把当前层的名称和相对位置交给本机模型。单一路径直接下钻，每层最多展示 24 项。后端再次按 UTF-8 名录预算（2,400 字节）缩小范围，只接受已展示的编号。每轮最多请求 12 层/页；优先沿首选分支找到正文，再轮到其他分支。Office/PDF 复用本机提取，Notebook 取单元格，源码取带行号的摘录。

目录首轮复用材料问答。最多三份摘录，每份保留约 1,250 字节，在用户提问上同时保存目录名、候选/排除数和选读轨迹。后续重试使用已保存的摘录。读取失败、没有可检索材料或模型不适用时提示用户。生成会话前的目录选择只在当前页面持有，刷新需重选。档案页原有目录入口也在模型调用前裁减候选路径，并显示实际展示数。

目录实验问答先按名称与类型列出报告/Notebook 候选，再对模型选中的文件提取片段；没有可用片段时沿用分层目录选材。Notebook 只取同一代码格的代码和已有文本输出（含 text/plain），不会执行代码或 OCR 截图。文档接口增加 fmt=doc，需要系统 PATH 中的 antiword 或 Git for Windows 自带的程序。未安装时返回可读错误，其他格式继续使用原有解析器。

课程清单先通过 POST /api/course-inventories 保存报告索引和 Notebook 相对路径；PUT /api/course-inventories/{cid}/{mid}/rows/{index} 保存该行报告依据、截图标记和最多三份带匹配理由的候选摘录。服务端核对会话归属、行号和目录范围，在行锁下接受相同内容重试、拒绝覆盖已存结论。清单存于独立助手消息，历史材料会话仍沿用原协议。选材仅用局部目录和报告点名的候选，未保存的文件句柄在刷新后失效。

课程清单的原始 rows 与人工 reviews 独立保存在同一条助手消息中，旧清单从空核对状态读取。保存核对须携带 review_revision。服务端只从该会话、该行的摘录构造预览；其他已登记路径可由本人标注版本，缺少历史输出时明确标注。确认入档再次校验核对版本和预览内容摘要，使用同一事务锁定目标档案，每个实验按会话、消息和行序生成稳定的条目标识。相同笔记重复提交不产生写入；发现手改、已移除条目或来源变化时整批中止。新建课程与新增笔记同事务，重试沿用创建请求标识。

回答草稿入口从持久化的助手消息及其当轮引用读取可选原句。后端由会话确定唯一目标档案，只接受原句的连续选区。以会话、消息和句段位置识别重复请求，在目标档案行锁内保存原句、人工改写、证据行和模拟标记。通用档案编辑接口保留历史来源；改写不等同于系统核验。Markdown 预览与下载复用同一渲染，模拟回答草稿在正文和浏览器下载文件名中加标记。
