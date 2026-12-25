"""版本化的本地结构化数据备份。文件包含用户内容，请按私人数据保存。"""

import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import DateTime, func, inspect, select
from sqlalchemy.engine import Engine

from app import models  # noqa: F401 注册关系表
from app.database import Base
from app.models.portfolio import Portfolio  # noqa: F401 注册经历表
from app.services.portfolio_attempts import stop_restored_attempts
from app.services.portfolio_recovery import validate_recovery

FORMAT = "mindsight.database"
VERSION = 2
MAX_BACKUP_BYTES = 64 * 1024 * 1024
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def snapshot(engine: Engine) -> dict:
    """短暂锁定项目表，兼容旧库中的非事务表。"""
    tables = {}
    with engine.connect() as conn:
        quote = conn.dialect.identifier_preparer.quote_identifier
        names = ", ".join(f"{quote(name)} READ" for name in Base.metadata.tables)
        conn.exec_driver_sql("LOCK TABLES " + names)
        try:
            for table in Base.metadata.sorted_tables:
                rows = conn.execute(select(table).order_by(*table.primary_key)).mappings()
                tables[table.name] = [
                    {key: value.isoformat() if isinstance(value, datetime) else value
                     for key, value in row.items()}
                    for row in rows
                ]
        finally:
            conn.exec_driver_sql("UNLOCK TABLES")
    return {"format": FORMAT, "version": VERSION, "tables": tables}


def make_document(engine):
    """生成可下载的备份，兼容没有生成时间的旧版。"""
    return dict(snapshot(engine), created_at=datetime.now(timezone.utc).isoformat())


def read_document(raw):
    """解析限制大小的 JSON，拒绝非标准值。"""
    if len(raw) > MAX_BACKUP_BYTES:
        raise ValueError("备份超过 64 MiB")

    def reject_constant(_):
        raise ValueError("备份包含无效的 JSON 数值")

    try:
        return json.loads(raw.decode("utf-8-sig"), parse_constant=reject_constant)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("无法读取备份 JSON，请检查文件是否完整") from exc


def migration_items(portfolios):
    """从已登记的材料生成清单，不读取磁盘或网络。"""
    items = []
    for portfolio in portfolios:
        entries = portfolio["entries"]
        if not isinstance(entries, list) or not isinstance(portfolio["title"], str):
            raise ValueError("经历材料数据无效")
        by_location = {}
        for entry in entries:
            if not isinstance(entry, dict) or entry.get("kind") not in ("note", "material"):
                raise ValueError("经历条目格式无效")
            if entry["kind"] != "material":
                continue
            location, title = entry.get("location", ""), entry.get("title")
            if not isinstance(location, str) or not isinstance(title, str):
                raise ValueError("材料名称或位置无效")
            location = location.strip()
            if location and location in by_location:
                titles = by_location[location]["titles"]
                if title not in titles:
                    titles.append(title)
                continue
            kind = "missing"
            if location:
                if re.match(r"^[a-z][a-z0-9+.-]*://", location, re.I):
                    kind = "link"
                elif location.startswith(("/", "\\")) or re.match(r"^[a-z]:[\\/]", location, re.I):
                    kind = "absolute"
                else:
                    kind = "relative"
            item = {"portfolio": portfolio["title"], "titles": [title], "location": location, "kind": kind}
            items.append(item)
            if location:
                by_location[location] = item
    return items


def document_summary(data):
    rows = validate_rows(data)
    created_at = data.get("created_at")
    if created_at is not None:
        try:
            created_at = datetime.fromisoformat(created_at).isoformat()
        except (ValueError, TypeError) as exc:
            raise ValueError("备份生成时间无效") from exc
    return {"version": data["version"], "created_at": created_at,
            "counts": {name: len(items) for name, items in rows.items()},
            "materials": migration_items(rows["portfolio"])}


def recovery_url(source_url, name):
    """仅从当前受信配置派生独立的本机恢复地址。"""
    if (source_url.get_backend_name() != "mysql" or source_url.host not in LOCAL_HOSTS
            or not re.fullmatch(r"mindsight_restore_[a-z0-9_]{1,46}", name)
            or name.casefold() == (source_url.database or "").casefold()):
        raise ValueError("请指定独立的本机空库，库名以 mindsight_restore_ 开头")
    return source_url.set(database=name)


def write_backup(engine: Engine, path: Path) -> dict:
    """先完整写入同目录临时文件，再以原子方式创建目标，拒绝覆盖。"""
    if path.exists():
        raise FileExistsError(path)
    data = snapshot(engine)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, encoding="utf-8", mode="w") as out:
        temporary = Path(out.name)
        try:
            json.dump(data, out, ensure_ascii=False, allow_nan=False)
            out.flush()
            os.fsync(out.fileno())
            out.close()
            os.link(temporary, path)
        finally:
            out.close()
            temporary.unlink(missing_ok=True)
    return {name: len(rows) for name, rows in data["tables"].items()}


def validate_rows(data: dict) -> dict:
    """检查格式、版本和完整列集合，并转换日期字段。"""
    if (not isinstance(data, dict) or data.get("format") != FORMAT
            or type(data.get("version")) is not int or data["version"] not in (1, VERSION)):
        raise ValueError("无法识别此备份版本")
    tables = data.get("tables")
    if not isinstance(tables, dict) or tables.keys() != Base.metadata.tables.keys():
        raise ValueError("备份表集合与当前版本不匹配")
    decoded = {}
    for table in Base.metadata.sorted_tables:
        rows = tables[table.name]
        if not isinstance(rows, list):
            raise ValueError(f"{table.name} 缺少有效数据列表")
        decoded[table.name] = []
        for row in rows:
            expected = set(table.columns.keys())
            if data["version"] == 1 and table.name == "portfolio":
                expected.remove("removed_entries")
            if not isinstance(row, dict) or row.keys() != expected:
                raise ValueError(f"{table.name} 列集合不完整")
            if table.name == "portfolio":
                validate_recovery(row["entries"], row.get("removed_entries"))
                row = {"removed_entries": [], **row}
            try:
                decoded[table.name].append({
                    column.name: datetime.fromisoformat(row[column.name])
                    if isinstance(column.type, DateTime) else row[column.name]
                    for column in table.columns
                })
            except (ValueError, TypeError) as exc:
                raise ValueError(f"{table.name} 中有无效时间字段") from exc
    return decoded


def restore(engine: Engine, data: dict) -> dict:
    """仅恢复独立命名的本地空库；约束错误回滚全部项目数据。"""
    url = engine.url
    if (url.get_backend_name() != "mysql" or url.host not in LOCAL_HOSTS
            or not re.fullmatch(r"mindsight_restore_[a-z0-9_]{1,46}", url.database or "")):
        raise ValueError("恢复目标必须是本地 mindsight_restore_ 开头的独立库")
    rows = validate_rows(data)
    with engine.connect() as conn:
        # 库名是独立的恢复命名空间，锁覆盖建表和写入，CLI 与网页共用。
        lock_name = url.database.lower()
        if conn.scalar(select(func.get_lock(lock_name, 0))) != 1:
            raise ValueError("目标库正在恢复，请先核对结果再重试")
        try:
            initial = inspect(conn)
            if set(initial.get_table_names()) - Base.metadata.tables.keys() or initial.get_view_names():
                raise ValueError("恢复目标含其他表或视图，请另建专用空库")
            Base.metadata.create_all(conn)
            conn.commit()
            with conn.begin():
                inspector = inspect(conn)
                for table in Base.metadata.sorted_tables:
                    options = inspector.get_table_options(table.name)
                    if options.get("mysql_engine", "").lower() != "innodb":
                        raise ValueError(f"恢复目标表必须使用 InnoDB（{table.name}）")
                for table in Base.metadata.sorted_tables:
                    if conn.execute(select(*table.primary_key).limit(1).with_for_update()).first():
                        raise ValueError(f"恢复目标已有数据（{table.name}）")
                for table in Base.metadata.sorted_tables:
                    if rows[table.name]:
                        if table.name == "message":
                            for row in rows[table.name]:
                                if row["role"] == "user":
                                    row["citations"] = stop_restored_attempts(row["citations"])
                        conn.execute(table.insert(), rows[table.name])
                    count = conn.scalar(select(func.count()).select_from(table))
                    if count != len(rows[table.name]):
                        raise ValueError(f"{table.name} 恢复数量不符")
        finally:
            if not conn.invalidated:
                conn.rollback()
                conn.scalar(select(func.release_lock(lock_name)))
    return {name: len(items) for name, items in rows.items()}
