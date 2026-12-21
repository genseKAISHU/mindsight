# BOOTSTRAP.md —— 从零到可运行 demo 的总操作手册

> 历史记录。当前产品定位和里程碑以 docs/PROJECT.md、docs/TASKS.md 为准。

> 用法：按顺序执行 ① 环境准备（一次性）→ ② 启动 Claude Code → ③ 粘贴对应模块的执行指令。
> 所有模块的"执行指令"都写在各自 spec 的最后（M0–M3 已备好）。

## ① 环境准备（一次性，约 30 分钟）

### 后端（conda env 已建 `bishe`）

```powershell
conda activate bishe
pip install fastapi "uvicorn[standard]" sqlalchemy pymysql cryptography chromadb python-dotenv httpx pytest
```

### 数据库（小皮面板 MySQL）

1. 安装并启动小皮面板（phpStudy）：https://www.xp.cn/ ，启动 **MySQL 8.0**（版本 < 5.7.6 没有 ngram 解析器，务必 8.0）
2. 在面板的数据库管理（phpMyAdmin）或命令行建库：
   ```sql
   CREATE DATABASE mindsight DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
   CREATE DATABASE mindsight_test DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
   ```
3. `backend/.env` 填写：`DB_URL=mysql+pymysql://root:你的密码@127.0.0.1:3306/mindsight?charset=utf8mb4`
4. 测试库 `mindsight_test` 供 pytest 使用（跑完清空即可）

### 前端

```powershell
node -v        # 确认 ≥ 18（已装 ✓）
```

### 本地模型（✅ 已就绪，无需再装）

已用自有 GGUF 注册到 Ollama，模型名 **`my-qwen-test`**（Qwen3.5-4B Uncensored Q4_K_M）。验证：

```powershell
ollama list            # 应能看到 my-qwen-test
ollama run my-qwen-test  # 能正常对话即通过
```

备注（供日后复现/迁移）：模型文件与 Modelfile 在 `D:\tool\develop\OLLAMA_MODELS`，注册命令 `ollama create my-qwen-test -f Modelfile`；若 Ollama 重启后找不到模型，检查 `OLLAMA_MODELS` 环境变量是否指向该目录。

## ② 启动 Claude Code

在 `E:\code\bishe` 目录打开 PowerShell：

```powershell
claude
```

首次会提示初始化；已有 `CLAUDE.md` 就选保留，不要让它覆盖。

## 附：宿舍网屏蔽 Clash / Claude Code 无法联网的解决顺序（成本从低到高）

1. **零成本先试**（5 分钟）：
   - Clash 换 **Reality / Hysteria2 / Trojan** 协议节点（比 SS/VMess 抗封锁）；
   - 打开 Clash Verge 的 **TUN 模式 + 服务模式**（虚拟网卡，绕开对系统代理端口的屏蔽）。
2. **上策（推荐）：opencode + 国内直连 API**——完全不依赖梯子：
   ```powershell
   opencode auth login    # 选 DeepSeek → 粘贴 API Key
   cd E:\code\bishe && opencode   # 模型选 deepseek-chat
   ```
   opencode 自动读取根目录 `AGENTS.md`（与 CLAUDE.md 同一套宪法），模块"执行指令"原样可粘。
3. **中策：Claude Code 配 API 中转**（想继续用 claude）：找国内可直连的 Anthropic API 中转站，设置环境变量后无需梯子：
   ```powershell
   $env:ANTHROPIC_BASE_URL="https://中转站地址"
   $env:ANTHROPIC_AUTH_TOKEN="中转站给的key"
   claude
   ```
   选口碑好的中转；价格比官方贵，按 token 计费。
4. **下策：换机场**——不推荐先做，花钱且宿舍网络环境不变，仍可能被扫。

## ③ 依次执行模块

按顺序，每个模块粘贴其 spec 里的「执行指令」，等它完成 → 你按 `docs/DOD.md` 验收 → 下一个：

1. M0 → 2. M1 → 3. M2 → 4. M3

预计节奏（agent 全包，你只验收）：M0 半天、M1 1–2 天、M2 1 天、M3 2–3 天；**v0 demo 约 1 周可见，2 周内可写进简历。**

## 常见坑

- Claude Code 在 Windows 用 PowerShell 执行命令；报 `conda` 找不到 → 先 `conda init powershell` 或换用 Anaconda PowerShell 终端启动 claude。
- MySQL 报 "Unknown parser ngram" → 版本低于 5.7.6，小皮面板里换成 MySQL 8.0。
- FULLTEXT 查询中文无结果 → 确认建索引时带了 `WITH PARSER ngram`；单词 1 个字搜不到是 ngram 默认行为，v0 可接受。
- Chroma 首次运行会联网下载默认 embedding 模型，失败则配代理或升级到 M4 的 bge-m3。
- `.env` 不提交 git；`.gitignore` 里加 `.env`、`chroma_data/`。
- 每完成一个模块就在本文件日期处记一行，方便复盘。

## 结构化数据备份与恢复

在 backend 目录执行：

```powershell
python -m scripts.database_backup backup "D:/backups/mindsight.json"
python -m scripts.database_backup restore "D:/backups/mindsight.json" --database mindsight_restore_check
```

请先建立备份文件的父目录及一个独立的空 MySQL 库（库名以 mindsight_restore_ 开头，字符集 utf8mb4）。账号需要源表读取与锁表权限，以及恢复库的建表和写入权限。备份期间短暂阻塞项目表写入；目标文件已存在、备份版本不符、恢复库已有数据或恢复表不可事务回滚时会拒绝操作。文件以明文保存于本机指定路径，包含用户内容和材料路径。

v1 保存八张项目表的行，包括经历、草稿、会话、引用、卡片关系和原时间戳。文件路径只是记录，关联的原始文件、模型和 .env 需分别保管。向量库属于可重建数据；首次启动恢复库时应给它单独的向量目录，确认模型配置后再重建。恢复命令只填充隔离库，不切换当前应用。
