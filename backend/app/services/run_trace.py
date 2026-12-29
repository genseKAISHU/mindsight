"""对话前台执行记录。每次重试单独保存，按提问加锁合并。"""

import json
from time import perf_counter_ns
from uuid import uuid4

from app.database import SessionLocal
from app.llm import choice_config, model_scope
from app.llm.telemetry import active_steps, elapsed_ms
from app.services.tool_evidence import public_run
from app.models import Conversation, Message

KEY = "run_trace_v1"


def runs_for(message):
    return [public_run(item[KEY]) for item in message.citations or [] if isinstance(item, dict) and KEY in item]


def _save(cid, mid, run):
    with SessionLocal() as db:
        db.get(Conversation, cid, with_for_update=True)
        message = db.get(Message, mid)
        if message is None or message.conversation_id != cid or message.role != "user":
            return
        rows = list(message.citations or [])
        for i, item in enumerate(rows):
            if isinstance(item, dict) and item.get(KEY, {}).get("id") == run["id"]:
                rows[i] = {KEY: run}
                break
        else:
            rows.append({KEY: run})
        message.citations = rows
        db.commit()


def traced(stream, cid, mid, attempt_id=None, *, choice=None):
    steps = []
    run = {"id": str(uuid4()), "attempt_id": str(attempt_id) if attempt_id else None,
           "status": "partial", "steps": steps}
    start = perf_counter_ns()
    finished = False
    observed = False
    cfg = choice_config(choice) if choice else None
    try:
        while True:
            # SSE 每次推进可能在不同工作线程上运行。
            token = active_steps.set(steps)
            try:
                with model_scope(cfg):
                    line = next(stream, None)
            finally:
                active_steps.reset(token)
            if line is None:
                break
            frame = json.loads(line)
            kind = frame["type"]
            if kind == "state" and not steps and not observed:
                yield line
                return
            observed = True
            if kind == "tool" and not frame.pop("measured", False):
                step = {"kind": "event", "name": frame["name"], "detail": frame["summary"]}
                if "duration_ms" in frame:
                    step.update(kind="tool", duration_ms=frame["duration_ms"])
                steps.append(step)
            if kind in {"tool", "done", "error", "state"}:
                finished = kind != "tool"
                run["status"] = {"done": "ok", "error": "failed", "state": "interrupted"}.get(kind, "partial")
                run["duration_ms"] = elapsed_ms(start)
                if kind == "done" and "tool_references" in frame:
                    run.update(answer_id=frame["message_id"], references=frame.pop("tool_references"))
                _save(cid, mid, run)
                frame["run"] = public_run(run)
                line = json.dumps(frame, ensure_ascii=False) + "\n\n"
            yield line
    finally:
        stream.close()
        if not finished and (observed or steps):
            run.update(status="interrupted", duration_ms=elapsed_ms(start))
            _save(cid, mid, run)
