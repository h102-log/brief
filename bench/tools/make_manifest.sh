#!/usr/bin/env bash
# 고정 단계 승인 뒤 한 번 실행: 고정 파일·픽스처·도구의 해시 목록을 만든다.
# 인자: 고정 폴더(bench/ 기준 상대 경로, 기본 fixed). 2차는 r2/fixed.
set -euo pipefail
cd "$(dirname "$0")/.."
F="${1:-fixed}"
{ find "$F" fixtures tools PLAN.md -type f ! -name MANIFEST.sha256 ! -path '*/__pycache__/*' | LC_ALL=C sort | xargs sha256sum; } > "$F/MANIFEST.sha256"
echo "files: $(wc -l < "$F/MANIFEST.sha256")  root: $(sha256sum "$F/MANIFEST.sha256" | cut -d' ' -f1)"
