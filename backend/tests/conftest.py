"""pytest 全局配置：切换到独立测试库 mindsight_test，避免污染开发库。

注意：必须在导入任何 app 模块之前，用 .env 里的真实 DB_URL 推导出测试库地址，
否则会连到开发库 mindsight。
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

_base_url = make_url(
    os.environ.get("DB_URL", "mysql+pymysql://root:@127.0.0.1:3306/mindsight?charset=utf8mb4")
)
_test_url = _base_url.set(database="mindsight_test")
os.environ["DB_URL"] = _test_url.render_as_string(hide_password=False)

# 测试强制走 mock LLM + 内存向量库: 不依赖 Ollama、不污染开发库 chroma_data
# 注意: 上面的 load_dotenv 已经把 .env 里的 LLM_PROVIDER=ollama 写进 os.environ,
# 用 setdefault 不会被覆盖 → Ollama 开着时测试会真的去打本地模型(推理慢,期间 MySQL 掐连接)
os.environ["LLM_PROVIDER"] = "mock"
os.environ["CHROMA_MODE"] = "ephemeral"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app.models  # noqa: E402,F401  确保模型注册
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402

TEST_ENGINE = create_engine(os.environ["DB_URL"], pool_pre_ping=True)
TestSession = sessionmaker(bind=TEST_ENGINE, autoflush=False, autocommit=False)


@pytest.fixture(scope="session", autouse=True)
def _prepare_database():
    """会话级：建表，结束后删表。"""
    Base.metadata.drop_all(TEST_ENGINE)
    Base.metadata.create_all(TEST_ENGINE)
    yield
    Base.metadata.drop_all(TEST_ENGINE)


@pytest.fixture(autouse=True)
def _clean_tables(_prepare_database):
    """每个测试前清空所有表，保证测试隔离。"""
    with TEST_ENGINE.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
    yield


@pytest.fixture()
def db():
    """独立数据库会话。"""
    session = TestSession()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db):
    """使用测试会话的 TestClient。"""

    def _override_get_db():
        yield db

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
