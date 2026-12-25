import json
from uuid import uuid4

import pytest

from app.services import portfolio_agent

METRIC_QUESTION = "三组已测学习率里哪组 Macro-F1 最高？比 DistilX 基线高多少？"
RULES_QUESTION = "课堂的评分前十例题和期末提交程序，筛选条件有什么区别？"
TUNING = """DistilX 学习率实验，测试集，数据集：LessonA
学习率,F1,Macro-F1
4e-5,0.40,0.8123
3e-5,0.50,0.7810
2e-5,0.62,0.7200"""
BASELINE = """基线模型性能对比，测试集，数据集：LessonA
Model,F1,Macro-F1
DistilX,0.51,0.7810
Alt,0.57,0.7790"""
CLASSROOM = "课堂示例：评分前10。使用 ratings.dat,movies.dat，按平均分排序。需要查看评分次数。"
SUBMISSION = """      .map(x => (x(0), x(1)))
      .filter(_._2 == "M")
    val matched = maleUsersRDD.join(ratingsRDD)
    val movieScoreRDD = matched
      .mapValues{case (totalScore, totalCount) => (totalScore / totalCount, totalCount)}
      .filter(_._2._2 >= 75)
    val finalRDD = movieScoreRDD
      .map{case (id, ((avgScore, count), movieName)) => (movieName, avgScore, count)}
      .sortBy(_._2, false)
    finalRDD.coalesce(1).saveAsTextFile(args(3))"""


class Reader:
    supports_tools = True

    def __init__(self, numbers):
        self.numbers = numbers
        self.calls = []

    def chat_raw(self, messages, tools):
        self.calls.append("selection")
        return {"tool_calls": [{"function": {"name": "read_sources", "arguments": {"numbers": self.numbers}}}]}

    def chat_complete(self, messages):
        self.calls.append("draft")
        return "提交程序有评分门槛 [1]。"  # 模拟已读材料却漏掉其他条件的旧答复。


def _run(client, db, monkeypatch, question, contents, numbers):
    reader = Reader(numbers)
    monkeypatch.setattr(portfolio_agent, "get_llm", lambda **_: reader)
    entries = [{"id": str(uuid4()), "kind": "material", "title": f"资料 {i}", "content": body}
               for i, body in enumerate(contents, 1)]
    archive = client.post("/api/portfolios", json={"title": "实验资料", "entries": entries}).raise_for_status().json()
    turn = client.post("/api/chat", json={"portfolio_id": archive["id"], "question": question}).raise_for_status().json()
    cid = turn["conversation_id"]
    response = client.get(f"/api/chat/{cid}/stream", params={"question_id": turn["message_id"], "attempt_id": turn["attempt_id"]})
    frames = [json.loads(line) for line in response.text.splitlines() if line]
    assert frames[-1]["type"] == "done", frames
    db.rollback()
    user, reply = client.get(f"/api/conversations/{cid}").raise_for_status().json()["messages"]
    attempt, = user["attempts"]
    assert attempt["answer_id"] == reply["id"] and attempt["sources"] == reply["citations"]
    assert len(attempt["sources"]) <= 4
    assert reader.calls == ["selection"]
    return frames, attempt, reply["content"], entries


@pytest.mark.parametrize("baseline", [BASELINE, BASELINE.replace("测试集", "验证集"), BASELINE.replace("Macro-F1", "Accuracy"), "其他记录"])
def test_metric_backfill_only_accepts_matching_baseline(client, db, monkeypatch, baseline):
    frames, attempt, answer, sources = _run(client, db, monkeypatch, METRIC_QUESTION, [baseline, TUNING], [2])
    check = attempt["evidence_check"]
    assert "0.8123" in answer and "4e-5" in answer
    assert sum(f.get("name") == "supplement_evidence" for f in frames) == 1
    assert check["requested"]
    if baseline == BASELINE:
        assert check["added_source_ids"] == [sources[0]["id"]]
        assert not check["remaining"]
        assert all(x in answer for x in ("0.7810", "0.0313", "3.13 个百分点", "[1][2]"))
    else:
        assert not check["added_source_ids"] and check["remaining"]
        assert "现有摘录还缺" in answer and "同口径基线 Macro-F1" in answer and "0.7810" not in answer


def test_combined_paper_can_replace_missing_baseline_table(client, db, monkeypatch):
    paper = """模型性能对比（测试集）
| 模型 | Macro-F1 |
|---|---|
| DistilX | 0.7810 |

DistilX 的学习率对比（测试集）
| 学习率 | Macro-F1 |
|---|---|
| 4e-5 | 0.8123 |
| 3e-5 | 0.7810 |"""
    _, attempt, answer, entries = _run(client, db, monkeypatch, METRIC_QUESTION, ["无关笔记", TUNING, paper], [2])
    assert attempt["evidence_check"]["added_source_ids"] == [entries[2]["id"]]
    assert "3.13 个百分点" in answer and "[2]" in answer


def test_disagreeing_baselines_leave_the_difference_open(client, db, monkeypatch):
    _, attempt, answer, _ = _run(client, db, monkeypatch, METRIC_QUESTION,
                                [BASELINE, TUNING, BASELINE.replace("0.7810", "0.7400")], [1, 2, 3])
    assert "0.8123" in answer and "个百分点" not in answer
    assert attempt["evidence_check"]["remaining"] == ["可确认的 DistilX 同口径基线 Macro-F1"]


@pytest.mark.parametrize("changed", [False, True])
def test_loaded_rules_skip_supplement_and_keep_each_condition(client, db, monkeypatch, changed):
    code = SUBMISSION
    if changed:
        code = (code.replace('"M"', '"F"').replace("maleUsersRDD", "femaleUsersRDD").replace(">= 75", "> 93")
                .replace("_._2, false", "_._2, true").replace("finalRDD.coalesce(1).saveAsTextFile(args(3))", "val top = finalRDD.take(7)"))
    frames, attempt, answer, _ = _run(client, db, monkeypatch, RULES_QUESTION, ["无关说明", code, CLASSROOM], [2, 3, 1])
    assert not any(f.get("name") == "supplement_evidence" for f in frames)
    assert attempt["evidence_check"] == {"requested": [], "added_source_ids": [], "remaining": []}
    assert "总体评分" in answer and "按平均分取前 10 名" in answer and "[2]" in answer
    required = ("女性", "多于 93", "按均分升序", "取前 7") if changed else ("男性", "至少 75", "按均分降序", "未截前十")
    assert all(text in answer for text in required) and "[1]" in answer
