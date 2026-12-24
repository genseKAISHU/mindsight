"""维护同一经历内活动条目与移除记录的互斥关系。"""

import json
from datetime import datetime, timezone
from uuid import UUID


MAX_REMOVED_BYTES = 8 * 1024 * 1024


def record_removals(old_entries, entries, removed):
    retained = {entry["id"] for entry in entries}
    if any(item["entry"]["id"] in retained for item in removed):
        raise ValueError("该条目已移除，请通过最近移除恢复")
    now = datetime.now(timezone.utc).isoformat()
    records = [*removed, *({"entry": entry, "index": index, "removed_at": now}
                          for index, entry in enumerate(old_entries) if entry["id"] not in retained)]
    if records != removed and len(json.dumps(records, ensure_ascii=False).encode()) > MAX_REMOVED_BYTES:
        raise ValueError("此档案的最近移除达到容量上限，本次移除未保存。可先恢复部分记录再试。")
    return records


def validate_recovery(entries, removed):
    """从备份恢复前验证条目身份和移除记录结构。"""
    def entry_id(entry):
        if (not isinstance(entry, dict) or entry.get("kind") not in ("note", "material")
                or not all(isinstance(entry.get(key), str) for key in ("id", "title", "content"))
                or not isinstance(entry.get("location", ""), str)):
            raise ValueError("档案条目格式无效")
        return str(UUID(entry["id"]))

    if not isinstance(entries, list) or (removed is not None and not isinstance(removed, list)):
        raise ValueError("档案条目或移除记录格式无效")
    seen = set()
    for entry in entries:
        uid = entry_id(entry)
        if uid in seen:
            raise ValueError("档案存在重复条目")
        seen.add(uid)
    for item in removed or []:
        if (not isinstance(item, dict) or type(item.get("index")) is not int or item["index"] < 0
                or not isinstance(item.get("removed_at"), str)):
            raise ValueError("移除记录格式无效")
        datetime.fromisoformat(item["removed_at"])
        uid = entry_id(item.get("entry"))
        if uid in seen:
            raise ValueError("活动条目与移除记录的编号重复")
        seen.add(uid)
