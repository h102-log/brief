#!/usr/bin/env bash
# 실행 산출물(/home/user/.bench-out)을 저장소의 bench/로 복사한다. 커밋 전에 실행한다.
set -euo pipefail
OUT="${BENCH_OUT:-/home/user/.bench-out}"
cd "$(dirname "$0")/.."
for d in runs grading results; do
  if [ -d "$OUT/$d" ]; then mkdir -p "$d"; cp -a "$OUT/$d/." "$d/"; fi
done
echo "synced from $OUT"
