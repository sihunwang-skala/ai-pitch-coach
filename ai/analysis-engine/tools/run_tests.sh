#!/usr/bin/env bash
# 엔진 자동 시험: LLM·실제 영상·data 폴더 없이 도는 시험만 모아 돌린다 (CI와 로컬 같은 명령, 06 구현기록 117).
#
# 왜: 11/30 데모 확인에서 숫자 대조 오탐 28건·메시지 오판이 나왔는데, 엔진 시험은 사람이 손으로 돌릴 때만 돌아
#     규칙을 고칠 때 다른 시험이 깨졌는지 알 수 없었다. PR마다 자동으로 돌게 한다
# 무엇을: tools/test_*.py 전부(아래 SKIP 빼고) + tools/test_*.mjs 중 데이터 없이 도는 것
#   - LLM은 각 시험이 가짜 call_llm으로 바꿔 끼운다. 혹시 진짜로 부르면 실패하도록 LLM 주소를 닫힌 포트로 둔다
# SKIP (이유):
#   - test_live_reuse.py: data/ 의 실제 리허설 영상·받아 적기가 필요(저장소 밖)
# 실행: bash tools/run_tests.sh   (엔진 폴더에서, 파이썬은 PYTHON 환경변수 또는 python3)
set -u
shopt -s nullglob  # test_*.mjs가 없어도(12/2 엔진 개발 화면 정리) 글자 그대로 돌리지 않게
cd "$(dirname "$0")/.."
PY="${PYTHON:-python3}"
export ENGINE_LOCAL_NO_AUTH=1
export LLM_PROVIDER=ollama OLLAMA_URL=http://127.0.0.1:9 PYTHONDONTWRITEBYTECODE=1
SKIP=" test_live_reuse.py "
fail=0
pass=0
for f in tools/test_*.py tools/test_*.mjs; do
  name=$(basename "$f")
  [[ "$SKIP" == *" $name "* ]] && { echo "건너뜀  $name"; continue; }
  if [[ "$f" == *.mjs ]]; then cmd=(node "$f"); else cmd=("$PY" "$f"); fi
  if out=$("${cmd[@]}" 2>&1); then
    echo "통과    $name"; pass=$((pass + 1))
  else
    echo "실패    $name"; echo "$out" | tail -20 | sed 's/^/        /'; fail=$((fail + 1))
  fi
done
echo "통과 $pass · 실패 $fail"
[ "$fail" -eq 0 ]
