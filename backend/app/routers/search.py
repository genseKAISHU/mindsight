"""全文搜索路由：响应结构与卡片列表一致（CardPage）。"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.card import CardPage
from app.services import search_service

router = APIRouter(prefix="/api", tags=["search"])


@router.get("/search", response_model=CardPage)
def search_cards(
    q: str = Query(default="", max_length=200, description="搜索关键词，为空返回空列表"),
    tag: str | None = Query(default=None, max_length=64, description="标签名精确过滤，可选"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """按关键词全文搜索卡片正文，按相关性倒序分页返回。"""
    items, total = search_service.search_cards(
        db, q=q, tag=tag, page=page, page_size=page_size
    )
    return {"items": items, "total": total}
