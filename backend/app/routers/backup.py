"""仅供本机设置页面使用的备份接口。"""

import hashlib
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.database import engine
from app.services import database_backup as backup


def require_local(request: Request):
    host = request.url.hostname
    origin = request.headers.get("origin")
    if (request.client is None or request.client.host not in backup.LOCAL_HOSTS
            or host not in backup.LOCAL_HOSTS or engine.url.host not in backup.LOCAL_HOSTS
            or request.headers.get("x-mindsight-local") != "backup"
            or (origin is not None and origin != f"{request.url.scheme}://{request.url.netloc}")
            or request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}):
        raise HTTPException(403, "请从设置页的本机地址使用备份与恢复")


router = APIRouter(prefix="/api/settings/backup", dependencies=[Depends(require_local)])


async def read_file(request):
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "请选择结构化 JSON 备份文件")
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > backup.MAX_BACKUP_BYTES:
            raise HTTPException(413, "备份文件不能超过 64 MiB")
        content.extend(chunk)
    return content


@router.post("/download")
def download():
    try:
        content = json.dumps(backup.make_document(engine), ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (SQLAlchemyError, TypeError, ValueError) as exc:
        raise HTTPException(503, "无法创建备份，请检查本机数据库及读取、锁表权限") from exc
    if len(content) > backup.MAX_BACKUP_BYTES:
        raise HTTPException(413, "备份超过网页的 64 MiB 上限，请使用命令行备份工具")
    name = datetime.now(timezone.utc).strftime("mindsight-backup-%Y%m%d-%H%M%SZ.json")
    return Response(content, media_type="application/json", headers={
        "Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store",
    })


def inspect_file(content):
    data = backup.read_document(content)
    return dict(backup.document_summary(data), fingerprint=hashlib.sha256(content).hexdigest())


@router.post("/check")
async def check(request: Request, response: Response):
    content = await read_file(request)
    response.headers["Cache-Control"] = "no-store"
    try:
        return await run_in_threadpool(inspect_file, content)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except (TypeError, OverflowError) as exc:
        raise HTTPException(422, "备份字段类型无效") from exc


def recover_file(content, database, fingerprint):
    if hashlib.sha256(content).hexdigest() != fingerprint:
        raise HTTPException(409, "文件与已检查的备份不一致，请重新检查")
    target_url = backup.recovery_url(engine.url, database)
    data = backup.read_document(content)
    backup.document_summary(data)
    target = create_engine(target_url)
    try:
        return {"database": database, "counts": backup.restore(target, data)}
    finally:
        target.dispose()


@router.post("/restore")
async def restore(request: Request, database: str, fingerprint: str):
    content = await read_file(request)
    try:
        return await run_in_threadpool(recover_file, content, database, fingerprint)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except IntegrityError as exc:
        raise HTTPException(422, "备份数据与数据库约束冲突，写入已回滚") from exc
    except SQLAlchemyError as exc:
        code = getattr(exc.orig, "args", (None,))[0] if getattr(exc, "orig", None) else None
        detail = {
            1049: "恢复库不存在，请先建立独立空库",
            1044: "恢复库权限不足，请检查账号的建表与写入权限",
            1045: "无法连接恢复库，请检查本机数据库账号",
            1142: "恢复库权限不足，请检查账号的建表与写入权限",
        }.get(code, "无法确认恢复结果，请先检查目标库，再决定是否重试")
        raise HTTPException(503, detail) from exc
