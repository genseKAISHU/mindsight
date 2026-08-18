"""数据库引擎与会话（SQLAlchemy 2.0）。

M0 只建引擎与 Session，不建表（建表由 M1 完成）。
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app import config

# pool_pre_ping：连接长时间空闲后自动探活，避免 MySQL 断连报错
engine = create_engine(config.DB_URL, pool_pre_ping=True, echo=False)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    """所有 ORM 模型的声明基类。"""


def get_db():
    """FastAPI 依赖：提供一个数据库会话，请求结束后关闭。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
