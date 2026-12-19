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
# 向量化用独立模型：生成模型(qwen35 架构)不支持 embedding,默认用 bge-m3
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "bge-m3")


# ---------- M3 RAG 追加配置（全部动态读 env，便于测试覆盖） ----------

def get_llm_provider() -> str:
    """当前 LLM provider 名称（每次实时读 env，测试可用环境变量切换）。"""
    return os.getenv("LLM_PROVIDER", LLM_PROVIDER)


# Chroma 持久化目录（默认 backend/chroma_data/）
CHROMA_DIR = os.getenv("CHROMA_DIR", str(BASE_DIR / "chroma_data"))

# OpenAI 兼容 provider 配置（.env 键：OPENAI_BASE_URL / OPENAI_API_KEY / OPENAI_MODEL）
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "")

# RAG 向量检索 Top-K
RAG_TOP_K = int(os.getenv("RAG_TOP_K", "5"))


def auto_tag_mood_enabled() -> bool:
    """是否为心情卡做「情绪自动标注」后台任务。

    心情打卡已降级为可选附带功能：默认关闭，避免录入后还要等本地模型标注。
    .env 里设 AUTO_TAG_MOOD=true 可重新开启（演示用）。
    """
    return os.getenv("AUTO_TAG_MOOD", "false").strip().lower() in {"1", "true", "yes", "on"}
