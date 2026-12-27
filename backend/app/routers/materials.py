"""从浏览器选定的文档中读取带位置的文字，不保存文件。"""
from io import BytesIO
import posixpath
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from typing import Literal
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pymupdf
from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

router = APIRouter(prefix="/api/materials", tags=["材料"])
MIB = 1024 * 1024
pdf_lock = Lock()


def pdf_units(data):
    with pdf_lock, pymupdf.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("请先选择可直接打开的 PDF")
        if len(doc) > 1000:
            raise ValueError("请将超过 1000 页的 PDF 分段后再读取")
        for index, page in enumerate(doc, 1):
            yield f"第 {index} 页", page.get_text()


def office_units(data, fmt):
    with ZipFile(BytesIO(data)) as archive:
        remaining = 32 * MIB

        def xml(part):
            nonlocal remaining
            info = archive.getinfo(part)
            if info.file_size > min(remaining, 12 * MIB):
                raise ValueError("文档正文过大，请分段后再读取")
            remaining -= info.file_size
            return ET.fromstring(archive.read(info))

        if fmt == "docx":
            body = xml("word/document.xml").find("{*}body")
            if body is None:
                raise ValueError("缺少 Word 正文")
            for number, paragraph in enumerate(body.iterfind(".//{*}p"), 1):
                yield f"正文第 {number} 段", "".join(t.text or "" for t in paragraph.iterfind(".//{*}t"))
            return
        rels = {r.get("Id"): r.get("Target") for r in xml("ppt/_rels/presentation.xml.rels")
                if r.get("Type", "").endswith("/slide") and r.get("TargetMode") != "External"}
        for number, slide in enumerate(xml("ppt/presentation.xml").findall("./{*}sldIdLst/{*}sldId"), 1):
            rid = next((v for k, v in slide.attrib.items() if k.endswith("}id")), None)
            target = rels[rid]
            path = posixpath.normpath(posixpath.join("ppt", target)).lstrip("/")
            paragraphs = xml(path).findall(".//{*}p")
            yield f"第 {number} 张幻灯片", "\n".join(
                "".join(t.text or "" for t in p.iterfind(".//{*}t")) for p in paragraphs)


def doc_units(data):
    tool = shutil.which("antiword")
    if not tool and (git := shutil.which("git")):
        candidate = Path(git).resolve().parent.parent / "mingw64/bin/antiword.exe"
        if candidate.is_file():
            tool = str(candidate)
    if not tool:
        raise ValueError("读取旧版 Word 需要本机安装 antiword")
    with TemporaryDirectory() as working:
        path = Path(working) / "source.doc"
        path.write_bytes(data)
        result = subprocess.run([tool, "-m", "UTF-8.txt", "-w", "0", str(path)],
                                capture_output=True, timeout=20, check=False)
    if result.returncode:
        raise ValueError("无法提取旧版 Word 正文")
    for number, line in enumerate(result.stdout.decode("utf8", errors="replace").splitlines(), 1):
        if line.strip() and line.strip() != "[pic]":
            yield f"提取文本第 {number} 行", line


def extract(data, fmt):
    units = []
    length = 0
    try:
        for label, text in pdf_units(data) if fmt == "pdf" else doc_units(data) if fmt == "doc" else office_units(data, fmt):
            text = text.strip()
            if text:
                length += len(text)
                if length > 2_000_000 or len(units) >= 20000:
                    raise ValueError("正文超过读取上限，请选择较小的文档")
                units.append({"label": label, "text": text})
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(422, "无法解析文档，请检查文件格式和内容") from exc
    if not units:
        raise HTTPException(422, "没有可提取的文字，图片和扫描件暂不支持识别")
    return {"units": units}


@router.post("/text")
async def material_text(request: Request, fmt: Literal["pdf", "doc", "docx", "pptx"]):
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "请提交文档文件")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 32 * MIB:
            raise HTTPException(413, "单份文档最多 32 MiB")
        data.extend(chunk)
    return await run_in_threadpool(extract, bytes(data), fmt)
