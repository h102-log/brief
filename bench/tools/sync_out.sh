#!/usr/bin/env bash
# 실행 산출물(/home/user/.bench-out)을 저장소의 bench/로 복사한다. 커밋 전에 실행한다.
# bench/runs·grading·results는 사본이므로 지우고 다시 복사한다(재실행으로 옮겨진 파일이 남지 않게).
set -euo pipefail
OUT="${BENCH_OUT:-/home/user/.bench-out}"
cd "$(dirname "$0")/.."
for d in runs grading results; do
  if [ -d "$OUT/$d" ]; then rm -rf "$d"; mkdir -p "$d"; cp -a "$OUT/$d/." "$d/"; fi
done
echo "synced from $OUT"
