#!/bin/sh
set -eu

dest=${1:?supply the MediaPipe asset directory}
runtime='https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm'
models='https://storage.googleapis.com/mediapipe-models'

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/wasm" "$stage/models"

fetch_verified() {
    url=$1
    asset=$2
    expected=$3
    curl --fail --show-error --silent --location --retry 3 "$url" --output "$stage/$asset"
    digest=$(sha256sum < "$stage/$asset")
    if [ "${digest%% *}" != "$expected" ]; then
        printf 'MediaPipe SHA-256 mismatch: %s\n' "$asset" >&2
        exit 1
    fi
}

runtime_asset() {
    fetch_verified "$runtime/$1" "wasm/$1" "$2"
}

model_asset() {
    filename=${1##*/}.task
    fetch_verified "$models/$1/float16/1/$filename" "models/$filename" "$2"
}

# Runtime digests match the npm archive pinned in pnpm-lock.yaml.
runtime_asset vision_wasm_internal.js        9440cf0cc0cea21800e31581ec32aeedcc5fbf9df4509796bbc7d3f99e52ab9c
runtime_asset vision_wasm_internal.wasm      f82a8e6c05e08a44cc9f9e7ec5f845935bcbb1b1500ebe8c2f4812fb4e2917dc
runtime_asset vision_wasm_nosimd_internal.js abe9b6fbeaf86fcb53a5edce3926c82ccb0619e18fed4d9d9ce561ee7f55e054
runtime_asset vision_wasm_nosimd_internal.wasm 38b61feab2fd7934e05cbe9f68baa308978a5e3b7f85c1913bb8ae89b8ef8b97

# Digests of the version 1 float16 objects in Google's mediapipe-models bucket.
model_asset face_landmarker/face_landmarker         64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff
model_asset pose_landmarker/pose_landmarker_lite     59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a
model_asset gesture_recognizer/gesture_recognizer   97952348cf6a6a4915c2ea1496b4b37ebabc50cbbf80571435643c455f2b0482

mkdir -p "$dest/wasm" "$dest/models"
cp "$stage/wasm/"* "$dest/wasm/"
cp "$stage/models/"* "$dest/models/"
