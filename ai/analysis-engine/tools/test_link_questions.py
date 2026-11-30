"""리포트 예상 질문 ↔ 질문 재료 근거 잇기 시험 (구현기록 172, 결정 7·결정기록 40).

판정: 같은 숫자·같은 주제 질문은 재료 근거(원문 확인된 evidence_refs)를 받고, 숫자가 다르거나 주제가 다른 질문은 "근거 확인 안 됨".
원래 칸(q·basis 등)은 그대로 남는다.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import qa_materials as Q  # noqa: E402

MATS = [
    {"id": "QM-001", "question": "제안서에는 '370통'인데 발표에서는 '삼백 통'이라고 하셨습니다. 어느 쪽이 맞습니까?",
     "evidence_refs": [{"source": "제안서", "quote": "하루 370통 감소"}]},
    {"id": "QM-002", "question": "RFP 기준 '90% 이상'과 제안 값 '90%'가 같습니다. 여유가 없는데 미달 위험은 어떻게 관리합니까?",
     "evidence_refs": [{"source": "RFP", "quote": "정답률 90% 이상"}]},
]
QS = [
    {"q": "하루 삼백 통이 줄어든다고 하셨는데, 제안서의 하루 370통과 수치가 다른 이유는 무엇입니까?", "basis": "재료2"},
    {"q": "개인정보를 외부 AI 서비스로 보내지 않는다고 하셨는데, 재식별 위험은 어떻게 막습니까?", "basis": "재료1"},
    {"q": "정답률 80% 기준으로 확대 여부를 정하는 이유는 무엇입니까?", "basis": ""},
]
bad = []
out = Q.link_questions(QS, MATS)
for name, got, want in [
    ("370 질문 → QM-001 근거", (out[0]["material_id"], out[0]["basis_status"], len(out[0]["evidence_refs"])), ("QM-001", "질문 재료 근거", 1)),
    ("개인정보 질문 → 근거 확인 안 됨", (out[1]["material_id"], out[1]["basis_status"]), (None, "근거 확인 안 됨")),
    ("80% 질문은 90% 재료에 안 붙음", out[2]["material_id"], None),
    ("원래 칸 그대로", (out[0]["q"], out[0]["basis"]), (QS[0]["q"], "재료2")),
]:
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got)
    if not ok:
        bad.append(name)
print("실패:", bad or "없음")
sys.exit(1 if bad else 0)
