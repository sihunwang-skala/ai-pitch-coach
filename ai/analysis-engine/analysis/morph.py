"""한국어 형태소 분석(Kiwi)을 분석할 때만 따로 띄운 프로세스에서 돌린다 (구현기록 74)

왜 따로 띄우나: Kiwi 기본 모델(kiwipiepy_model 0.24, CoNg)은 읽으면 메모리를 약 0.5GB 더 쓴다(읽기 약 0.8초).
  엔진 Pod 메모리는 3Gi이고 GPU 서버가 꺼져 있으면 Whisper도 엔진 안에서 돈다 → 서버에 늘 올려 두지 않고,
  말버릇을 계산하는 몇 초 동안만 자식 프로세스로 띄웠다가 끝나면 내린다(프로세스가 끝나면 메모리가 운영체제로 돌아감).
  더 작은 모델(knlm·sbg)은 이 패키지에 없어 고를 수 없었다(진행기록 282). 사용자 결정: 진행기록 283
쓰는 법: tokenize(["문장1", "문장2", ...]) → [[(형태, 품사, 글자 시작, 글자 길이), ...], ...] 또는 None
  - None: kiwipiepy가 없거나, 자식 프로세스가 실패·시간 초과(MORPH_TIMEOUT초). 부르는 쪽(habits)은 낱말 기준으로 대신한다
  - 품사는 세종 품사(NNG 일반명사, MAG 일반부사, MAJ 접속부사, IC 감탄사, EF 끝맺는 어미, EC 잇는 어미, J* 조사, SL 외국어 …)
자식 프로세스: python -m analysis.morph (표준 입력 JSON 목록 → 표준 출력 JSON)
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MORPH_TIMEOUT = float(os.environ.get("MORPH_TIMEOUT", "60"))  # 초. 15분 발표 문장 수백 개면 1~2초(구현기록 74), 넉넉히


def tokenize(texts):
    """문장 목록을 자식 프로세스의 Kiwi로 형태소 분석한다. 실패하면 None(엔진 분석은 계속)."""
    if not texts:
        return []
    try:
        r = subprocess.run([sys.executable, "-m", "analysis.morph"], cwd=ROOT, input=json.dumps(texts, ensure_ascii=False),
                           capture_output=True, text=True, timeout=MORPH_TIMEOUT)
        if r.returncode != 0:
            print("형태소 분석 실패:", r.stderr.strip()[-300:], file=sys.stderr)
            return None
        return [[tuple(t) for t in sent] for sent in json.loads(r.stdout)]
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        print("형태소 분석 실패:", type(e).__name__, file=sys.stderr)
        return None


def _main():
    """자식 프로세스 본체: Kiwi를 한 번 읽고 받은 문장을 모두 분석해 돌려준 뒤 끝난다."""
    from kiwipiepy import Kiwi
    texts = json.loads(sys.stdin.read())
    kiwi = Kiwi()
    out = [[(t.form, t.tag, t.start, t.len) for t in kiwi.tokenize(s)] for s in texts]
    sys.stdout.write(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    _main()
