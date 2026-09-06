"""FastAPI 应用入口。"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import models  # noqa: F401  确保所有模型注册到 Base.metadata
from app.database import Base, engine
from app.routers import cards, health, tags


@asynccontextmanager
async def lifespan(_: FastAPI):
    # 启动时建表（幂等，v0 不用迁移工具）
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="MindSight 心知", version="0.1.0", lifespan=lifespan)

app.include_router(health.router)
app.include_router(cards.router)
app.include_router(tags.router)


@app.get("/")
def root():
    """根路径说明。"""
    return {"message": "MindSight 心知 API", "docs": "/docs"}
