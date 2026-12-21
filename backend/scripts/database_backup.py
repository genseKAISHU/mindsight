"""从 backend 运行 python -m scripts.database_backup --help。"""

import argparse
import json
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError

from app.database import engine
from app.services.database_backup import restore, write_backup


def main():
    parser = argparse.ArgumentParser(description="心知本地结构化数据备份")
    parser.add_argument("operation", choices=["backup", "restore"])
    parser.add_argument("file", type=Path)
    parser.add_argument("--database", help="本地空恢复库名，需要预先创建")
    args = parser.parse_args()
    try:
        if args.operation == "backup":
            counts = write_backup(engine, args.file)
        else:
            if not args.database or args.database == engine.url.database:
                parser.error("请指定独立恢复库")
            target = create_engine(engine.url.set(database=args.database))
            try:
                counts = restore(target, json.loads(args.file.read_text(encoding="utf-8")))
            finally:
                target.dispose()
    except (ValueError, TypeError, OSError) as exc:
        parser.exit(1, f"备份操作失败：{exc}\n")
    except SQLAlchemyError as exc:
        # 避免在终端输出备份正文或连接信息。
        parser.exit(1, f"备份操作失败：数据库错误（{type(exc).__name__}）\n")
    print(json.dumps(counts, ensure_ascii=False))


if __name__ == "__main__":
    main()
