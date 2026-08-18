"""健康检查路由。"""

from fastapi import APIRouter

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health_check():
    """返回服务存活状态，供前端与运维探活。"""
    return {"status": "ok"}
