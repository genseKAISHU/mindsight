"""仅允许可信本机页面登记与启动 stdio 服务。"""
import sys
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.services import stdio_registry as registry

LOCAL = {"localhost", "127.0.0.1", "::1"}


def authorized(request: Request):
    return (request.client and request.client.host in LOCAL and request.url.hostname in LOCAL
            and request.headers.get("x-mindsight-local") == "stdio"
            and request.headers.get("sec-fetch-site") not in {"cross-site", "same-site"}
            and request.headers.get("origin", str(request.base_url).rstrip("/")) == str(request.base_url).rstrip("/"))


def require_local(request: Request):
    if not authorized(request):
        raise HTTPException(403, "请在本机页面管理和使用 stdio MCP")


router = APIRouter(prefix="/api/stdio", dependencies=[Depends(require_local)])


class Config(BaseModel):
    label: str = Field(min_length=1, max_length=100)
    command: str = Field(min_length=1, max_length=2048)
    args: list[str] = Field(max_length=32)
    root: str = Field(default="", max_length=2048)
    version: str | None = None


@router.get("")
def listing():
    rows = registry.servers()
    for row in rows:
        row["tools"] = [dict(t, signature=registry.fingerprint(t)) for t in row["tools"]]
    return {"servers": rows, "reader": {"command": sys.executable,
            "args": ["-I", "-X", "utf8", str(registry.DB.parent/"app/services/course_reader_mcp.py")]}}


@router.post("")
@router.put("/{identifier}")
def configure(body: Config, identifier: str | None = None):
    path = Path(body.command)
    if not path.is_absolute() or str(path).startswith("\\\\"):
        raise HTTPException(422, "需要本机可执行文件绝对路径")
    if body.root and (not Path(body.root).is_absolute() or not Path(body.root).is_dir()):
        raise HTTPException(422, "课程根目录不存在")
    try:
        return {"id": registry.save(body.model_dump(exclude={"version"}), identifier, body.version)}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/{identifier}/discover")
def discover(identifier: str, version: str):
    try:
        return registry.discover(identifier, version)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
