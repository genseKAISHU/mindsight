"""FastAPI 应用入口。"""

from fastapi import FastAPI

from app.routers import health

app = FastAPI(title="MindSight 心知", version="0.1.0")

app.include_router(health.router)


@app.get("/")
def root():
    """根路径说明。"""
    return {"message": "MindSight 心知 API", "docs": "/docs"}
