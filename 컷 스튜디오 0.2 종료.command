#!/bin/zsh
set -euo pipefail
url='http://127.0.0.1:8768'
health="$(/usr/bin/curl --noproxy '*' -fsS --max-time 2 "$url/api/health" 2>/dev/null || true)"
if [[ "$health" != *'"app": "cut-studio-unified"'* ]]; then
  echo '실행 중인 컷 스튜디오 0.2가 없어요.'
  exit 0
fi
answer="$(/usr/bin/curl --noproxy '*' -sS --max-time 2 -X POST -H 'X-Cut-Studio: local' "$url/api/shutdown")"
if [[ "$answer" = *'"ok": true'* ]]; then
  echo '컷 스튜디오를 종료했어요. 저장된 프로젝트와 MP4는 그대로 있어요.'
else
  printf '%s\n' "$answer"
  exit 1
fi
