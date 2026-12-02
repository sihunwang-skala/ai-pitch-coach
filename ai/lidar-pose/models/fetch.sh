#!/bin/sh
set -eu
cd "$(dirname "$0")"

model=pose_landmarker.task
url=https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task
sha256=59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a

verify() {
    printf '%s  %s\n' "$sha256" "$1" | shasum -a 256 -c - >/dev/null
}

if [ -f "$model" ] && verify "$model"; then
    exit 0
fi

tmp=$(mktemp "./$model.XXXXXX")
trap 'rm -f "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
curl --fail --silent --show-error --location --retry 3 "$url" --output "$tmp"
verify "$tmp"
mv "$tmp" "$model"
