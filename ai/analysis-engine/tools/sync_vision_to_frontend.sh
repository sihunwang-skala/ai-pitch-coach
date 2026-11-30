#!/bin/sh
# 엔진의 감지 모듈(web/js/vision/)을 팀 React 앱(frontend/src/lib/vision/)으로 복사한다 (고도화 22번, React_감지_연결안_1129 4절).
# 왜 복사: 프론트 Docker 이미지는 frontend/ 폴더만 가지고 빌드해서 엔진 폴더를 직접 import할 수 없다.
#   원본은 엔진 하나로 두고, 엔진에서 고칠 때마다 같은 PR에서 이 스크립트를 돌려 복사본을 맞춘다.
# 바뀌는 것: "@sync:mediapipe" 줄의 import 경로만 npm 패키지 "@mediapipe/tasks-vision"으로(엔진은 fetch_mediapipe.sh로 받은 파일).
#   앱 package.json에 "@mediapipe/tasks-vision": "0.10.14"(fetch_mediapipe.sh의 V와 같은 판)가 있어야 한다.
#   모델·wasm은 앱이 MotionDetector.init의 base로 주소를 넘긴다(프론트 이미지의 public/mediapipe/).
# 사용: sh tools/sync_vision_to_frontend.sh          → 복사
#       sh tools/sync_vision_to_frontend.sh --check  → 복사본이 원본과 같은지만 확인(다르면 1로 끝남, CI용)
set -e
cd "$(dirname "$0")/.."
SRC=web/js/vision
DST=../../frontend/src/lib/vision
MP_FROM='"../../vendor/mediapipe/vision_bundle.mjs"'
MP_TO='"@mediapipe/tasks-vision"'

render() { # 원본 파일 하나 → 복사본 내용(표준 출력)
  c="//"
  echo "$c 자동 복사본 — 원본: ai/analysis-engine/$1"
  echo "$c 직접 고치지 말 것. 원본을 고친 뒤 ai/analysis-engine/tools/sync_vision_to_frontend.sh를 돌린다."
  sed "/@sync:mediapipe/s#$MP_FROM#$MP_TO#" "$1"
}

[ "$1" = "--check" ] && CHECK=1 || CHECK=0
[ -d "$DST" ] || { [ $CHECK = 1 ] && { echo "복사본 없음: $DST"; exit 1; }; mkdir -p "$DST"; }
status=0
for f in "$SRC"/*.js "$SRC"/*.d.ts; do
  name=$(basename "$f")
  if [ $CHECK = 1 ]; then
    render "$f" | cmp -s - "$DST/$name" || { echo "다름: $name (sync_vision_to_frontend.sh를 돌리세요)"; status=1; }
  else
    render "$f" > "$DST/$name"
    echo "복사: $DST/$name"
  fi
done
# 원본에서 지운 파일은 복사본에서도 지운다
for f in "$DST"/*; do
  [ -e "$SRC/$(basename "$f")" ] && continue
  if [ $CHECK = 1 ]; then echo "원본에 없음: $(basename "$f")"; status=1; else rm "$f"; echo "지움: $f"; fi
done
exit $status
