"""M8 设置路由: 配置读写 / 连通性测试 / Markdown 导入导出。"""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.services import settings_service

router = APIRouter(prefix="/api/settings", tags=["settings"])


class SettingsIn(BaseModel):
    provider: str = Field(default="ollama")
    ollama_base_url: str = ""
    ollama_model: str = ""
    ollama_embed_model: str = ""
    openai_base_url: str = ""
    openai_model: str = ""
    openai_api_key: str | None = Field(default=None, description="空/缺省表示不修改")


class ImportIn(BaseModel):
    content: str = Field(min_length=1, max_length=2_000_000)


@router.get("")
def get_settings():
    return settings_service.read_settings()


@router.put("")
def put_settings(payload: SettingsIn):
    try:
        return settings_service.update_settings(payload.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.post("/test")
def test_settings(payload: SettingsIn | None = None):
    """连通性测试:传表单值则先临时应用再测,不落盘。"""
    return settings_service.test_connectivity(payload.model_dump() if payload else None)


@router.get("/export.md")
def export_markdown(db: Session = Depends(get_db)):
    md = settings_service.export_markdown(db)
    filename = f"mindsight-export-{datetime.now().strftime('%Y%m%d-%H%M')}.md"
    return Response(
        content=md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/import", status_code=201)
def import_markdown(payload: ImportIn, db: Session = Depends(get_db)):
    return settings_service.import_markdown(db, payload.content)
