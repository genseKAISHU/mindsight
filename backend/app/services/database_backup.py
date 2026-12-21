"""版本化的本地结构化数据备份。文件包含用户内容，请按私人数据保存。"""

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

from sqlalchemy import DateTime, func, inspect, select
from sqlalchemy.engine import Engine

from app import models  # noqa: F401 注册关系表
from app.database import Base
from app.models.portfolio import Portfolio  # noqa: F401 注册经历表

FORMAT = "mindsight.database"
VERSION = 1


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
    if not isinstance(data, dict) or data.get("format") != FORMAT or data.get("version") != VERSION:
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
            if not isinstance(row, dict) or row.keys() != set(table.columns.keys()):
                raise ValueError(f"{table.name} 列集合不完整")
            decoded[table.name].append({
                column.name: datetime.fromisoformat(row[column.name])
                if isinstance(column.type, DateTime) else row[column.name]
                for column in table.columns
            })
    return decoded


def restore(engine: Engine, data: dict) -> dict:
    """仅恢复独立命名的本地空库；约束错误回滚全部项目数据。"""
    url = engine.url
    if (url.get_backend_name() != "mysql" or url.host not in {"localhost", "127.0.0.1", "::1"}
            or not (url.database or "").startswith("mindsight_restore_")):
        raise ValueError("恢复目标必须是本地 mindsight_restore_ 开头的独立库")
    rows = validate_rows(data)
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        inspector = inspect(conn)
        for table in Base.metadata.sorted_tables:
            options = inspector.get_table_options(table.name)
            if options.get("mysql_engine", "").lower() != "innodb":
                raise ValueError(f"恢复目标表必须使用 InnoDB（{table.name}）")
        for table in Base.metadata.sorted_tables:
            # 用当前读检查空库。直到事务结束才释放行与间隙锁。
            if conn.execute(select(*table.primary_key).limit(1).with_for_update()).first():
                raise ValueError(f"恢复目标已有数据（{table.name}）")
        for table in Base.metadata.sorted_tables:
            for row in rows[table.name]:
                conn.execute(table.insert(), row)
            count = conn.scalar(select(func.count()).select_from(table))
            if count != len(rows[table.name]):
                raise ValueError(f"{table.name} 恢复数量不符")
    return {name: len(items) for name, items in rows.items()}
