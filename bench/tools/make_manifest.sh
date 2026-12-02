#!/usr/bin/env bash
# 1단계 승인 뒤 한 번 실행: 고정 파일·픽스처·도구의 해시 목록을 만든다.
set -euo pipefail
cd "$(dirname "$0")/.."
{ find fixed fixtures tools PLAN.md -type f ! -name MANIFEST.sha256 ! -path '*/__pycache__/*' | LC_ALL=C sort | xargs sha256sum; } > fixed/MANIFEST.sha256
echo "files: $(wc -l < fixed/MANIFEST.sha256)  root: $(sha256sum fixed/MANIFEST.sha256 | cut -d' ' -f1)"
