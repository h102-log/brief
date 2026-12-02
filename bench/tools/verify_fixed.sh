#!/usr/bin/env bash
# 사전 등록한 고정 파일이 바뀌지 않았는지 확인한다. 어긋나면 0이 아닌 값으로 끝난다.
# 인자: 고정 폴더(bench/ 기준 상대 경로, 기본 fixed). 2차는 r2/fixed.
set -euo pipefail
cd "$(dirname "$0")/.."
F="${1:-fixed}"
sha256sum --quiet -c "$F/MANIFEST.sha256" && echo "고정 파일 일치($F): $(wc -l < "$F/MANIFEST.sha256")개, 루트 $(sha256sum "$F/MANIFEST.sha256" | cut -c1-16)"
