"""仅在当前对话执行期间收集步骤。模型回包只取名称与计数。"""

from contextlib import contextmanager
from contextvars import ContextVar
from time import perf_counter_ns

active_steps = ContextVar("active_steps", default=None)


def elapsed_ms(start):
    return round((perf_counter_ns() - start) / 1_000_000, 3)


@contextmanager
def measure(kind, name):
    row = {"kind": kind, "name": name, "status": "running"}
    steps = active_steps.get()
    if steps is not None:
        steps.append(row)
    start = perf_counter_ns()
    try:
        yield row
    except GeneratorExit:
        row["status"] = "interrupted"
        raise
    except Exception:
        row["status"] = "failed"
        raise
    else:
        if row["status"] == "running":
            row["status"] = "ok"
    finally:
        row["duration_ms"] = elapsed_ms(start)


def reported(row, model, input_tokens, output_tokens=None):
    if isinstance(model, str) and model.strip():
        row["name"] = model
    for key, count in (("input_tokens", input_tokens), ("output_tokens", output_tokens)):
        if type(count) is int and count >= 0:
            row[key] = count
