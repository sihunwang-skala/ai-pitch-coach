"""발표 시작·끝 인사와 기존 RC2 시간 점검을 점수 밖의 체크리스트로 표시한다."""
import re

from . import audio, rules
from .habits import EDGE_SEC

# 발화 내용을 찾아야 하므로 "여러분", "감사 결과"처럼 단독으로 인사가 아닌 말은 제외한다.
OPENING = re.compile(r"(?<!\w)(안녕\s*하십니까|안녕\s*하세요|반갑습니다)(?!\w)")
QA_INVITATION = r"질문(?:을)?\s*받겠습니다"
CLOSING = re.compile(r"(?<!\w)(감사\s*(?:합니다|드립니다)|고맙습니다|"
                     rf"발표를?\s*(?:마칩니다|마치겠습니다)|^이상입니다)(?:[,.!?…]*\s+{QA_INVITATION})?[.!?…]*$")
# 끝인사 뒤에 질의응답 안내나 짧은 추임새가 붙을 수 있다.
AFTER_CLOSING = re.compile(rf"(?:{QA_INVITATION}|네|예)[.!?…]*$")


def build(words, rule_checks):
    sentences = audio.sentences([w for w in words if w["word"].strip()])
    opening = closing = None
    if sentences:
        first = sentences[0][0]["start"]
        last = sentences[-1][-1]["end"]
        opening = False
        for sentence in sentences:
            if sentence[0]["start"] > first + EDGE_SEC:
                break
            text = " ".join(w["word"] for w in sentence if w["start"] <= first + EDGE_SEC)
            if OPENING.search(text):
                opening = True
                break

        closing = False
        for sentence in reversed(sentences):
            text = " ".join(w["word"] for w in sentence if w["end"] >= last - EDGE_SEC).strip()
            if not AFTER_CLOSING.fullmatch(text):
                closing = bool(CLOSING.search(text))
                break

    checks = []
    for kind, label, ok in (("opening_greeting", "시작 인사", opening),
                            ("closing_greeting", "끝 인사", closing)):
        if ok is None:
            message = f"전사가 없어 {label} 표현을 확인할 수 없어요."
        elif ok:
            message = f"전사에서 {label} 표현을 확인했어요."
        else:
            message = f"전사에서 {label} 표현을 확인하지 못했어요."
        checks.append({"kind": kind, "ok": ok, "message": message})

    rc2 = next((c for c in (rule_checks or {}).get("checks", []) if c["id"] == "RC2"), None)
    status_ok = {rules.ST_CLEAR: True, rules.ST_FLAG: False}
    checks.append({"kind": "time_limit", "rule_ref": "RC2",
                   "ok": status_ok.get(rc2["status"]) if rc2 else None,
                   "message": rc2["message"] if rc2 else "시간 점검 결과가 없어 확인하지 않았어요."})
    return checks
