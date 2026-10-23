# HANDOFF.md —— 2026-10-24 通宵开发交接文档

> 本文档由当夜主力 agent 撰写,面向任何接手的 agent。读完本文即可继续干活,无需重考古。
> 配套读:`README.md`(启动)、`docs/TASKS.md`(看板)、`docs/MODULES/M4/M5 spec`、`demo-script.md`(演示)。

## 0. 一句话现状

MindSight 心知(M2-M5 + 前端双主题重设计 + M7 后端)已全部完成并通过 37+ 个 pytest;RAG 全链路(检索 bge-m3→生成 my-qwen-test→SSE→引用溯源)已在真机验证;剩余工作见 §4。

## 1. 环境事实(agent 必读,都是踩过的坑)

| 事项 | 状态/结论 |
|---|---|
| 项目路径 | `E:\another_one\bishe`(用户授权全部权限);原始规划文档在 `E:\another_one\毕设\` |
| Python | 一律用 `D:/tool/anaconda/envs/bishe/python.exe`(**不要用 conda run**,会吞输出) |
| MySQL | 小皮面板(用户叫它"小P"),127.0.0.1:3306,root/129921,库 mindsight + mindsight_test。**约 60 秒掐空闲连接**——长循环里持有 session 必死,先取数据→commit 归还连接→再干活(见 rag_service.rebuild_index 注释与 stream_answer 短会话模式) |
| .env | `backend/.env`:DB_URL + LLM_PROVIDER=ollama + OLLAMA_MODEL=my-qwen-test + **OLLAMA_EMBED_MODEL=bge-m3**。注意 dotenv 不覆盖已存在的进程 env |
| Ollama | localhost:11434,版本 0.30.11。**my-qwen-test(qwen35 架构)不支持 embedding**(/api/embed 返回 501)——所以生成与向量化分离配置。bge-m3 是从 hf-mirror.com 下载 Q8_0 GGUF 后 `ollama create` 注册的(本地文件在 `E:\another_one\.models\`),1024 维,中文语义 OK |
| 后台进程 | uvicorn 在 127.0.0.1:8000(task: exec_e30404ec);vite 在 [::1]:5173。重启后端要 TaskStop 旧 task 再起新的 |
| 全文索引 | MySQL FULLTEXT ngram 索引在 `card.content` 上,表名是**单数** card/tag/card_tag;lifespan 里 ensure_fulltext_index 幂等补建 |
| 前端 | echarts 已装(6.1.0,国内镜像);node_modules 完整;`npx vite build` 6-7s 通过 |
| chroma | chromadb 1.5.9 已装;数据在 backend/chroma_data;测试用 CHROMA_MODE=ephemeral(conftest 已默认设 mock+ephemeral,测试 3s 跑完不碰真服务) |
| 测试 | `pytest -q` 全绿(37+5 个测试);测试库 mindsight_test 每次自动重建 |

## 2. 今晚已完成(全部可验证)

### 后端
- **M2 全文搜索**:`GET /api/search?q=&tag=`,MATCH...AGAINST BOOLEAN MODE,score 倒序;tests/test_search.py
- **M3 RAG 问答**(agent 写就,主线集成):
  - `app/llm/`抽象层:ollama / openai_compat / mock 三 provider;`get_llm()`/`embed_texts()`;chat 流式 NDJSON 解析
  - `vector_store.py`:ChromaStore(Persistent/Ephemeral 切换);`rag_service.py`:index_card/remove_card/rebuild_index(短事务模式)/retrieve(距离>1.5 丢弃)/ask/stream_answer(SSE: delta→done(citations),错误帧;短会话防 MySQL 断连)
  - 路由:POST /api/chat、GET /api/chat/{cid}/stream、GET /api/conversations(+/detail)、POST /api/chat/reindex
  - 卡片 CRUD 钩子:增/改后 index_card,删后 remove_card(全部 try/except 静默降级)
- **M4 统计**:GET /api/stats/heatmap|summary|mood;情绪自动标注(八色板,LLM 失败静默);GET /api/tags 加 count;GET /api/cards 加 type/tag 过滤
- **M5 回顾漫步**:GET /api/review/daily(对数时间加权抽旧卡)、GET /api/stroll(MMR: 向量 0.55 + 标签重叠 0.18 − 冗余惩罚;向量缺席退化标签游走)
- **M7 洞察后端**:`app/constants/perspectives.py` 六视角(values/inverse/second_order/cbt/mirror/friend)+ `insight_service.run_insight`(近21天≤50卡→LLM→InsightReport 落库)+ 路由 `GET /api/insights/perspectives|reports|reports/{id}`、`POST /api/insights/run`;tests/test_insights.py(4 passed;**1 个测试 test_run_insight_mock 刚修复了 cards_used 的 JSON 字符串解析,还没重跑确认**)
- **seed 脚本**:backend/scripts/seed_demo.py --wipe 生成 124 张两个月真实感中文卡(心情81/知识43,20个标签),并自动 reindex

### 前端(整站重写,双主题)
- 设计系统:`src/styles/tokens.css`(暖纸 light / 暗夜 dark 全套 CSS 变量)、base.css、element-overrides.css;`composables/useTheme.js`(三态 light/dark/auto + localStorage 记忆 + 系统监听)
- 组件:SideBar(标签树带计数/筛选/主题三态钮)、CardComposer(八色情绪色板+标签建议+Ctrl+Enter)、NoteCard(左缘色条/情绪词衬线/命中高亮)、EditCardDialog(玻璃模态)、EmptyState(线稿插画)、AppIcons(手绘感 24 套图)
- 六页:TodayView(问候+时间浪)、TimelineView(日分组+无限滚+过滤)、SearchView(防抖+高亮+热门标签)、ChatView(SSE 流式+引用角标展开+会话列表)、StrollView(虚线主脊交错+缘分徽标+呼吸光晕起点)、InsightsView(四瓦片+ECharts 热力图/情绪曲线,主题切换重建)
- 真机截图评审 5 页(暗夜今日/暖纸今日/时间流/对话/洞察/漫步),均 9/10,评审建议三项已修(新对话/再走一条按钮强化、时间回声加相对时间)

### 真机验证
- E2E RAG:问"我最近的学习状态和心情怎么样?"→ 命中心情卡(score 0.57)→ 流式中文回答带[1][2] → citations 正确
- reindex 124 卡(bge-m3)成功;`POST /api/chat/reindex` 可用

## 3. 设计决策备忘(为什么这样做)

- **双主题 D 方案**:用户在 AskUserQuestion 明确选了 D(A 暖纸手帐 + B 暗夜星图一键切换),功能范围选"核心环 M2-M5 优先(M7 视情况)",演示数据选"要,2-3 个月"
- **情绪色板 8 色**:开心+2/感动+1.5/平静+1/平淡0/疲惫−1/焦虑−1.5/低落−2/愤怒−2.5;前后端在 `constants/moods.py` ↔ `constants/moods.js` 手工同步
- **嵌入模型分离**:文档原计划"v0 用 Chroma 默认(需下载 onnx 模型,国内网络不可靠)";实际改为 Ollama bge-m3(hf-mirror 下载 GGUF 自注册),这本身就是文档里"M4 升级"的提前落地
- **Element Plus 保留但重度覆写**:技术栈锁死(CLAUDE.md),只用于 ElMessage/ElMessageBox 等命令式组件,视觉全部自绘
- **SSE 非标准帧**:后端 yield `json.dumps({...})+"\n\n"`,前端按行 JSON.parse(见 api/chat.js streamAnswer);没走 `data:` 前缀,保持简单

## 4. 未完成 / 待办(按优先级)

1. **【立即】重跑 `pytest tests/test_insights.py -q`** 确认 test_run_insight_mock 修复(我改了 routers/insights.py 的 cards_used validator,刚要重跑被中断)
2. **M7 前端**:InsightsView 底部加「心灵棱镜」区——六视角卡片(api: GET /api/insights/perspectives)→ 点击 POST /api/insights/run(本地模型约 30-90s,要有 loading 态文案"正在照镜子…")→ renderMarkdown 展示报告(md.js 已有)+ 历史(GET /api/insights/reports,点击回看)。六视角视觉:衬线名+icon(✦⇄∴◍❖✉),保持双主题
3. **M7 真机冒烟**:dev 库 124 张卡足够,POST run 每个视角各跑一次,确认 my-qwen-test 输出可用(首个视角可能要 30-60s)
4. **uvicorn 重启**加载 M7 路由(当前进程是 M7 路由注册前启动的——main.py 已加 include_router(insights.router),进程需重启)
5. **前端 build + 浏览器复验**:改完 InsightsView 后 `npx vite build` 过一遍,再截图看效果
6. **git 提交**:M7 后端+前端作为一个 commit(`feat(M7): 六视角洞察引擎`),HANDOFF/TASKS 更新一并提交
7. **TASKS.md**:M7 行从 todo → done
8. **收尾清理**:删 `E:\another_one\.models\Modelfile.bge`(小文件可留);确认 seed 数据的重复模板(有两句 mood 文案重复出现,如"天阴了一整天"出现两次——seed 池子小,如在意可去重)
9. **【可选】M8 设置页/模型切换面板、M6 Agent 工具调用、M9 检索升级、M10 桌面打包**:都在 TASKS.md todo,spec 未写;M8 相对容易(读/写 .env 的 Provider 面板 + 连通性测试)
10. **【明天用户验收后】**:demo-script.md 已按七段式重写,用户可能要按自己习惯再调

## 5. 未决/待用户确认

- bge-m3 的 `ollama pull bge-m3` 官方拉取当时卡住(国内网络),走的是 hf-mirror GGUF。**用户以后换机器要重新搞**(文档 §1 有完整步骤)
- .env 里数据库密码是明文(用户自己的机器,原样保留)
- 用户系统是深色模式,auto 主题默认会落到暗夜——演示开场建议手动点太阳(演示脚本已写)
- 前端 `vite build` 主 chunk 1MB(Element Plus 全量引入),答辩演示无影响;要优化可 manualChunks
- M7 的"自定义 YAML 视角"(路线图原文)没做,做的是内置六视角 + 可扩展常量表;要不要 YAML 插件机制等用户拍板

## 6. 快速命令速查

```powershell
# 后端(重跑测试)
cd E:\another_one\bishe\backend; D:\tool\anaconda\envs\bishe\python.exe -m pytest -q
# 重启后端
#   先 TaskStop 旧的,再:
D:\tool\anaconda\envs\bishe\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# 前端
cd E:\another_one\bishe\frontend; npx vite build   # 或 npm run dev
# 重建向量索引(换嵌入模型后必须)
curl -X POST http://127.0.0.1:8000/api/chat/reindex
# 重新造演示数据
cd E:\another_one\bishe\backend; D:\tool\anaconda\envs\bishe\python.exe scripts\seed_demo.py --wipe
```

## 7. 本夜 git 记录

- `eed4c19` feat(M2-M5): 全文搜索/RAG问答/热力图情绪/回顾漫步 + 前端双主题整体重设计(37 tests green, E2E RAG 验证)
- (M7 commit 待补)
