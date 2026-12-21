#!/bin/zsh
set -euo pipefail
root="$(cd -- "$(dirname -- "$0")" && pwd)"
data="$root/data"
port=8768
url="http://127.0.0.1:$port"
python=/opt/homebrew/bin/python3
[[ -x "$python" ]] || python=/usr/bin/python3
expected="$(<"$root/VERSION")"
mkdir -p "$data"
working() {
   /usr/bin/curl --noproxy '*' -fsS --max-time 1 "$url/api/health" 2>/dev/null \
     | "$python" -c 'import json,sys
try:
    d=json.load(sys.stdin)
    sys.exit(0 if d.get("app")=="cut-studio-unified" and d.get("version")==sys.argv[1] else 1)
except Exception:sys.exit(1)' "$expected"
}
if ! working; then
   lock="$data/.starting"
   if mkdir "$lock" 2>/dev/null; then
      trap 'rmdir "$lock" 2>/dev/null || true' EXIT
      : >> "$data/server.log"
      PATH="/opt/homebrew/bin:/usr/bin:/bin" /usr/bin/nohup "$python" "$root/server.py" --port "$port" >> "$data/server.log" 2>&1 </dev/null &
      started=$!
      for ((tries=0;tries<45;tries++)); do
         working && break
         if ! kill -0 "$started" 2>/dev/null; then break; fi
         sleep 0.4
      done
   else
      for ((tries=0;tries<45;tries++)); do
         working && break
         sleep 0.4
      done
   fi
fi
if ! working; then
  echo '컷 스튜디오를 열지 못했어요. 이전 컷 스튜디오가 실행 중이면 종료한 뒤 다시 열어주세요.'
  tail -8 "$data/server.log" 2>/dev/null || true
  exit 1
fi
echo "컷 스튜디오 $expected 준비 완료: $url/"
if [[ "${1:-}" != "--no-browser" ]]; then
  chrome="/Applications/Google Chrome.app"
  if [[ -d "$chrome" ]]; then /usr/bin/open -a "$chrome" "$url/"
  else /usr/bin/open "$url/"
  fi
fi
