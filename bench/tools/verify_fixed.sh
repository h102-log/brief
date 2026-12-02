#!/usr/bin/env bash
# 사전 등록한 고정 파일이 바뀌지 않았는지 확인한다. 어긋나면 0이 아닌 값으로 끝난다.
set -euo pipefail
cd "$(dirname "$0")/.."
sha256sum --quiet -c fixed/MANIFEST.sha256 && echo "고정 파일 일치: $(wc -l < fixed/MANIFEST.sha256)개, 루트 $(sha256sum fixed/MANIFEST.sha256 | cut -c1-16)"
