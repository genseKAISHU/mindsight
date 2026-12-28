from app.services.resume_evidence import resume_evidence, course_resume


def test_pending_versions_keep_separate_outputs_and_no_claims():
    lines = ["报告：课程报告", "提交版本待确认。", "报告对应文件", "dir/one.ipynb · 第 6 个代码单元格",
             "已保存输出：", "Test images shape: (28, 28)", "", "报告对应文件",
             "dir/two.ipynb · 第 20 个代码单元格", *(["代码"]*55), "已保存输出：", "Accuracy: 0.951"]
    content = resume_evidence("哪些结果可以写进简历", lines)
    answer = course_resume([{"title":"实验", "content":content}])
    assert "one.ipynb · 第 6 个代码单元格：`Test images shape" in answer
    assert "two.ipynb · 第 20 个代码单元格：`Accuracy: 0.951" in answer
    assert "提交版本待确认" in answer and "本人提交版本及具体负责的工作" in answer
    assert resume_evidence("解释实验",lines) is None
def test_mixed_requires_exact_path_and_duties():
    lines = ["报告：摘要","本人核对版本：work/run.ipynb · 提交版","本人补充分工：我负责核对输出。"]
    for path,acc in [("example/run.ipynb","0.99"),("work/run.ipynb","0.83")]:
        lines.extend(["报告对应文件",path+" · 第 2 个代码单元格","已保存输出：","Test Accuracy: "+acc,""])
    def answer(rows):
        text = resume_evidence("哪些可以写进简历",rows)
        return course_resume([{"title":"课程","content":text}])
    sentence = answer(lines).split("可用于简历的表述")[-1]
    assert "0.83" in sentence and "0.99" not in sentence and "我负责核对输出" in sentence
    assert "可用于简历的表述" not in answer([s for s in lines if not s.startswith("本人补充分工")])
    assert "可用于简历的表述" not in answer([*lines,"提交版本待确认。"])
