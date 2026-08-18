"""应用配置：从 backend/.env 加载环境变量。

所有密钥与连接串一律走 .env，禁止硬编码；.env 不进 git（见 .gitignore）。
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# backend/.env（相对本文件的上级目录即 backend/）
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# 数据库连接串（MySQL 8，本地小皮面板实例）
DB_URL = os.getenv(
    "DB_URL",
    "mysql+pymysql://root:@127.0.0.1:3306/mindsight?charset=utf8mb4",
)

# LLM 配置（M3 接入，M0 先占位；provider 见 docs/ARCHITECTURE.md）
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "my-qwen-test")
