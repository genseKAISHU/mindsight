from app.services.resume_evidence import resume_evidence, pending_resume


def test_pending_versions_keep_separate_outputs_and_no_claims():
    lines = ["报告：课程报告", "提交版本待确认。", "报告对应文件", "dir/one.ipynb · 第 6 个代码单元格",
             "已保存输出：", "Test images shape: (28, 28)", "", "报告对应文件",
             "dir/two.ipynb · 第 20 个代码单元格", *(["代码"]*55), "已保存输出：", "Accuracy: 0.951"]
    content = resume_evidence("哪些结果可以写进简历", lines)
    answer = pending_resume([{"title":"实验", "content":content}])
    assert "one.ipynb · 第 6 个代码单元格：`Test images shape" in answer
    assert "two.ipynb · 第 20 个代码单元格：`Accuracy: 0.951" in answer
    assert "提交版本待确认" in answer and "本人提交版本及具体负责的工作" in answer
    assert resume_evidence("解释实验",lines) is None
