"""PPTX 표의 열 순서, 빈 셀, 셀 안 문단과 실제 발표 장 번호를 검증한다."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis.crosscheck import check_numbers
from analysis.messages import visible_pptx_slides

namespaces = ('xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
              'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"')


def paragraph(text):
    return f"<a:p><a:r><a:t>{text}</a:t></a:r></a:p>"


def row(*values):
    cells = ["<a:tc><a:txBody>" + "".join(paragraph(s) for s in value.split("\n"))
             + "</a:txBody></a:tc>" for value in values]
    return "<a:tr>" + "".join(cells) + "</a:tr>"


with TemporaryDirectory() as folder:
    path = Path(folder) / "table.pptx"
    title = "<p:sp><p:txBody>" + paragraph("시범 운영 점검") + "</p:txBody></p:sp>"
    table = ("<p:graphicFrame><a:graphic><a:graphicData><a:tbl>"
             + row("항목", "기준", "미달 시 조치")
             + row("정답률", "95% 이상", "원인 검토\n확대 제외")
             + row("응답 시간", "", "재측정")
             + "</a:tbl></a:graphicData></a:graphic></p:graphicFrame>")
    with ZipFile(path, "w") as deck:
        deck.writestr("ppt/slides/slide1.xml", f'<p:sld {namespaces} show="0">{table}</p:sld>')
        deck.writestr("ppt/slides/slide2.xml", f"<p:sld {namespaces}>{title}{table}</p:sld>")
        deck.writestr("ppt/slides/slide3.xml", f"<p:sld {namespaces}>{title}</p:sld>")
    slides, hidden = visible_pptx_slides(path)

assert hidden == 1 and [s["n"] for s in slides] == [1, 2]
assert slides[0]["tables"] == [{"header": ["항목", "기준", "미달 시 조치"],
                                "rows": [["정답률", "95% 이상", "원인 검토\n확대 제외"],
                                         ["응답 시간", "", "재측정"]]}]
assert slides[0]["text"].splitlines() == [
    "시범 운영 점검",
    "항목: 정답률 · 기준: 95% 이상 · 미달 시 조치: 원인 검토 확대 제외",
    "항목: 응답 시간 · 미달 시 조치: 재측정",
]
assert slides[0]["text"].count("95% 이상") == 1
assert slides[1]["text"] == "시범 운영 점검"
assert slides[1]["tables"] == []
comparison = check_numbers([{"start": 2, "text": "시범 운영의 정답률 기준은 90% 이상입니다."}], slides[0]["text"])
assert [(item["said_value"], item["doc_value"]) for item in comparison["mismatches"]] == [(90, 95)]
print("PPTX 표의 머리글·셀·본문 분리와 실제 발표 번호 통과")
