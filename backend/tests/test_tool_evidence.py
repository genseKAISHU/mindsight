"""模拟模型的回答文本，与真实本机 Qwen 走查分开。"""
from app.services.tool_evidence import check_answer, public_run, reference_options, rows


def test_read_citation_must_match_actual_call_position_and_quote():
    step = {"evidence_id": "Ecurrent", "tool": "read_lines", "result": {
        "path": "code.py", "start": 463, "end": 465, "lines": ["x = 1", " print(x)", " "]}}
    calls = {"Ecurrent": step}
    def cite(eid, key, quote):
        return check_answer(f"程序打印了它。【{eid}/{key}｜{quote}】", calls)[0]
    assert cite("Ecurrent", "L464", "print(x)")["key"] == "L464"
    assert "不一致" in cite("Ecurrent", "L465", "print(x)")["reason"]
    assert "保存的返回" in cite("Ecurrent", "L462", "print(x)")["reason"]
    assert "本次运行" in cite("Eprevious", "L464", "print(x)")["reason"]
    assert check_answer("在第 465 行打印。", calls) == []
    assert "code.py · 第 464 行 → 【Ecurrent/L464｜print(x)】" in reference_options(step)


def test_snapshot_projection_is_offline_and_preserves_original():
    search = {"tool": "search_text", "result": {"hits": [{"path": "code.py", "line": 464}], "skipped": 2}}
    run = {"steps": [search]}
    snapshot, = public_run(run)["steps"][0]["evidence_rows"]
    assert snapshot == {"key": "H1", "label": "搜索命中 · 仅位置", "text": "code.py:464"}
    assert "evidence_rows" not in search
    assert "保存的返回" in check_answer("【Esearch/L464｜print(x)】", {"Esearch": search})[0]["reason"]
    assert not rows({"status": "failed", "result": {"error": "failed"}})


def test_generic_fields_and_clipped_result_only_expose_retained_values():
    cal = {"evidence_id": "Eday", "result": {"iso_year": 2026, "iso_week": 53}}
    assert check_answer("【Eday/F1｜53】", {"Eday": cal})[0]["label"] == "iso_week"
    assert "不一致" in check_answer("【Eday/F1｜2026】", {"Eday": cal})[0]["reason"]
    clipped = {"truncated": True, "result": {"excerpt": "first"}}
    assert "不一致" in check_answer("【Eclip/F1｜first and rest】", {"Eclip": clipped})[0]["reason"]
