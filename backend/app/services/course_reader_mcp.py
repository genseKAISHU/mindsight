"""受限的课程文本读取器。启动方指定根目录，模型只能提交相对路径。"""
import os
import stat
from pathlib import Path, PureWindowsPath

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

server = FastMCP("course-materials")
readonly = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
EXT = {".py", ".scala", ".java", ".c", ".cpp", ".h", ".sql", ".md", ".txt"}
LIMIT = 1024 * 1024


def root_dir():
    root = Path(os.environ["MINDSIGHT_COURSE_ROOT"])
    if not root.is_absolute() or root != root.resolve(strict=True) or not root.is_dir() or str(root).startswith("\\\\"):
        raise ValueError("请选择本机真实课程目录")
    return root


def checked(root, relative):
    win = PureWindowsPath(relative)
    if not relative or win.anchor or ".." in win.parts or ":" in relative or win.is_reserved():
        raise ValueError("只允许根目录内的相对文件名")
    target = root / relative
    if target.suffix.lower() not in EXT or target != target.resolve(strict=True) or not target.is_relative_to(root):
        raise ValueError("文件不在授权范围")
    return target


def lines(root, relative):
    target = checked(root, relative)
    with target.open("rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > LIMIT:
            raise ValueError("文件类型、链接或大小不受支持")
        if os.name == "nt":
            import ctypes
            import msvcrt
            buf = ctypes.create_unicode_buffer(32768)
            n = ctypes.windll.kernel32.GetFinalPathNameByHandleW(
                ctypes.c_void_p(msvcrt.get_osfhandle(stream.fileno())), buf, len(buf), 0)
            if not 0 < n < len(buf) or Path(buf.value.removeprefix("\\\\?\\")) != target:
                raise ValueError("文件实际位置已变化")
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT or b"\0" in raw:
        raise ValueError("仅支持小型文本文件")
    return raw.decode("utf-8-sig").splitlines()


def files(root):
    for folder, dirs, names in os.walk(root, followlinks=False):
        path = Path(folder)
        if path != path.resolve(strict=True) or not path.is_relative_to(root):
            dirs.clear()
            continue
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in {"node_modules", "__pycache__"}
                         and not (path/d).is_symlink() and not (path/d).is_junction())
        for name in sorted(names):
            target = path / name
            if not name.startswith(".") and target.suffix.lower() in EXT and not target.is_symlink():
                try:
                    relative = target.relative_to(root).as_posix()
                    if checked(root, relative).stat().st_nlink == 1:
                        yield relative
                except (ValueError, OSError):
                    continue


@server.tool(annotations=readonly)
def list_files() -> dict:
    """列出授权目录内支持的文本文件相对路径，最多 100 个。"""
    from itertools import islice
    items = list(islice(files(root_dir()), 101))
    return {"files": items[:100], "truncated": len(items) > 100}


@server.tool(annotations=readonly)
def search_text(keyword: str) -> dict:
    """搜索一个非空字面关键词。仅返回相对文件名和命中行号，不返回正文。"""
    if not keyword.strip() or len(keyword) > 120:
        raise ValueError("关键词需要 1 至 120 字")
    root = root_dir()
    hits = []
    skipped = 0
    for i, name in enumerate(files(root)):
        if i >= 200:
            return {"hits": hits, "truncated": True, "skipped": skipped}
        try:
            content = lines(root, name)
        except (ValueError, OSError):
            skipped += 1
            continue
        for line, value in enumerate(content, 1):
            if keyword.casefold() in value.casefold():
                hits.append({"path": name, "line": line})
                if len(hits) == 20:
                    return {"hits": hits, "truncated": True, "skipped": skipped}
    return {"hits": hits, "truncated": False, "skipped": skipped}


@server.tool(annotations=readonly)
def read_lines(path: str, start: int, end: int) -> dict:
    """按相对路径和起止行读取正文，从第 1 行起，含结束行，每次最多 12 行。"""
    if not 1 <= start <= end < start + 12:
        raise ValueError("需要 1 至 12 行的有效范围")
    try:
        content = lines(root_dir(), path)
    except (ValueError, OSError) as exc:
        raise ValueError("无法读取此相对路径，请检查范围、编码和大小") from exc
    if start > len(content):
        raise ValueError("起始行超过文件长度")
    selected = content[start-1:end]
    return {"path": path, "start": start, "end": start+len(selected)-1, "lines": [s[:400] for s in selected],
            "truncated": any(len(s)>400 for s in selected)}


if __name__ == "__main__":
    root_dir()
    server.run(transport="stdio")
