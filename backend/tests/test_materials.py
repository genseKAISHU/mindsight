from io import BytesIO
from zipfile import ZipFile


def test_slide_order_comes_from_presentation(client):
    stream = BytesIO()
    with ZipFile(stream, "w") as z:
        z.writestr("ppt/presentation.xml", '<p xmlns:r="urn:rel"><sldIdLst><sldId r:id="b"/><sldId r:id="a"/></sldIdLst></p>')
        z.writestr("ppt/_rels/presentation.xml.rels", '<rels><r Id="a" Type="rel/slide" Target="slides/slide1.xml"/>'
                   '<r Id="b" Type="rel/slide" Target="slides/slide2.xml"/></rels>')
        for i in (1, 2):
            z.writestr(f"ppt/slides/slide{i}.xml", f"<slide><p><t>原文件 {i}</t></p></slide>")
    r = client.post("/api/materials/text?fmt=pptx", content=stream.getvalue(),
                    headers={"Content-Type": "application/octet-stream"})
    assert r.json()["units"] == [{"label": "第 1 张幻灯片", "text": "原文件 2"},
                                 {"label": "第 2 张幻灯片", "text": "原文件 1"}]


def test_bad_document_gives_readable_error(client):
    r = client.post("/api/materials/text?fmt=docx", content=b"not a document",
                    headers={"Content-Type": "application/octet-stream"})
    assert r.status_code == 422 and "文档" in r.json()["detail"]
