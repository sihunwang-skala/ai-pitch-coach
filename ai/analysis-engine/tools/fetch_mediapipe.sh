#!/bin/sh
# MediaPipe 라이브러리·모델을 web/vendor/mediapipe에 내려받는다 (한 번만).
# 이후 화면은 CDN 없이 이 컴퓨터의 파일만 쓴다. (gesture-script-demo(Cue)의 로컬 제공 방식을 따름)
set -e
cd "$(dirname "$0")/.."
V=0.10.14
D=web/vendor/mediapipe
mkdir -p $D/wasm $D/models
NPM=https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@$V
curl -sfL $NPM/vision_bundle.mjs -o $D/vision_bundle.mjs
for f in vision_wasm_internal.js vision_wasm_internal.wasm vision_wasm_nosimd_internal.js vision_wasm_nosimd_internal.wasm; do
  curl -sfL $NPM/wasm/$f -o $D/wasm/$f
done
M=https://storage.googleapis.com/mediapipe-models
get() { [ -s $D/models/$1 ] || curl -sfL $M/$2 -o $D/models/$1; }
get face_landmarker.task face_landmarker/face_landmarker/float16/1/face_landmarker.task
get pose_landmarker_lite.task pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task
get pose_landmarker_full.task pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task
get pose_landmarker_heavy.task pose_landmarker/pose_landmarker_heavy/float16/1/pose_landmarker_heavy.task
get hand_landmarker.task hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task
get gesture_recognizer.task gesture_recognizer/gesture_recognizer/float16/1/gesture_recognizer.task
echo "완료: $(du -sh $D | cut -f1)"
