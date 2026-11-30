#!/bin/sh
set -eu

dest=${1:?supply the MediaPipe asset directory}
mkdir -p "$dest/wasm" "$dest/models"
runtime='https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm'
models='https://storage.googleapis.com/mediapipe-models'

fetch() {
    curl --fail --show-error --silent --location --retry 3 "$1" --output "$2"
}

for stem in vision_wasm_internal vision_wasm_nosimd_internal; do
    for ext in js wasm; do
        fetch "$runtime/$stem.$ext" "$dest/wasm/$stem.$ext"
    done
done

for model in face_landmarker/face_landmarker pose_landmarker/pose_landmarker_lite gesture_recognizer/gesture_recognizer; do
    filename=${model##*/}.task
    fetch "$models/$model/float16/1/$filename" "$dest/models/$filename"
done
