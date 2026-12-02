#!/usr/bin/env bash
# 실행 산출물(/home/user/.bench-out)을 저장소의 bench/로 복사한다. 커밋 전에 실행한다.
# bench/runs·grading·results는 사본이므로 지우고 다시 복사한다(재실행으로 옮겨진 파일이 남지 않게).
# 인자: 받을 폴더(bench/ 기준 상대 경로, 기본 .). 2차는 BENCH_OUT=/home/user/.bench-out-r2 와 함께 r2.
set -euo pipefail
OUT="${BENCH_OUT:-/home/user/.bench-out}"
cd "$(dirname "$0")/.."
DEST="${1:-.}"
mkdir -p "$DEST"
for d in runs grading results; do
  if [ -d "$OUT/$d" ]; then rm -rf "$DEST/$d"; mkdir -p "$DEST/$d"; cp -a "$OUT/$d/." "$DEST/$d/"; fi
done
echo "synced from $OUT to $DEST"
