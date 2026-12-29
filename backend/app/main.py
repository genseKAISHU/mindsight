"""FastAPI 应用入口。"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import models  # noqa: F401  确保所有模型注册到 Base.metadata
from app.database import Base, engine
from app.migrations import (
    ensure_conversation_portfolio,
    ensure_card_category,
    ensure_portfolio_candidates,
    ensure_conversation_summary,
    ensure_fulltext_index,
)
from app.routers import answer_drafts, course_inventory, course_review, stdio
from app.routers import (
    backup,
    cards,
    chat,
    experience,
    health,
    insights,
    materials,
    portfolios,
    review,
    search,
    settings,
    stats,
    tags,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # 启动时建表（幂等，v0 不用迁移工具）
    Base.metadata.create_all(bind=engine)
    # 给 card.content 补 ngram 全文索引（幂等）
    ensure_fulltext_index(engine)
    # 给 conversation 补 summary 列（M6 会话记忆,幂等）
    ensure_conversation_summary(engine)
    # 给 card 补 category 列（大学生活归档分类,幂等）
    ensure_conversation_portfolio(engine)
    ensure_card_category(engine)
    ensure_portfolio_candidates(engine)
    yield


app = FastAPI(title="MindSight 心知", version="0.2.0", lifespan=lifespan)

app.include_router(backup.router)
app.include_router(stdio.router)
app.include_router(health.router)
app.include_router(cards.router)
app.include_router(tags.router)
app.include_router(search.router)
app.include_router(chat.router)
app.include_router(answer_drafts.router)
app.include_router(course_inventory.router)
app.include_router(course_review.router)
app.include_router(stats.router)
app.include_router(review.router)
app.include_router(insights.router)
app.include_router(settings.router)
app.include_router(experience.router)
app.include_router(portfolios.router)
app.include_router(materials.router)


@app.get("/")
def root():
    """根路径说明。"""
    return {"message": "MindSight 心知 API", "docs": "/docs"}
