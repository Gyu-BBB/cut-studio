#!/bin/zsh
set -euo pipefail
unset CUT_STUDIO_EXPERIMENTAL_FRACTIONAL
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
root="$(cd -- "$(dirname -- "$0")" && pwd)"
data="$root/data"
port=8768
url="http://127.0.0.1:$port"
# A portable source deployment never attaches to the ordinary editor or preview.
if [[ -f "$root/OFFLINE_SOURCE_MANIFEST.json" ]]; then
   if [[ "${1:-}" != "--offline-toolchain-check" && "${1:-}" != "--offline-workspace" ]]; then
      echo '[오프라인 소스 배포] OFFLINE_START.md를 열고 준비한 로컬 도구를 지정하세요.' >&2
      exit 2
   fi
   if [[ "${1:-}" == "--offline-workspace" && "${2:-}" =~ '^0*(8768|18768)$' ]]; then
      echo '[오프라인 소스 배포] 일반 앱과 미리보기 포트는 사용할 수 없어요.' >&2
      exit 2
   fi
fi
# Explicit foreground mode for offline-prepared executables; no PATH search,
# no built-in Python installer stub, and never touch the normal editor port.
if [[ "${1:-}" == "--offline-toolchain-check" || "${1:-}" == "--offline-workspace" ]]; then
   mode=check; port_args=()
   if [[ "$1" == "--offline-workspace" && "$#" -eq 4 ]]; then
      mode=workspace; port_args=("$2"); shift
   elif [[ "$1" != "--offline-toolchain-check" || "$#" -ne 3 ]]; then
      echo '사용법: --offline-toolchain-check Python절대경로 미디어도구폴더 또는 --offline-workspace 포트 Python절대경로 미디어도구폴더'
      exit 2
   fi
   python="$2"
   if [[ "$python" != /* || ! -f "$python" || ! -x "$python" || "${python:A}" == /usr/bin/python3 ]]; then
      echo '[실행 불가] 설치 준비가 끝난 Python 3.10 이상 실행 파일의 절대 경로를 지정하세요.'
      exit 1
   fi
   unset DYLD_LIBRARY_PATH DYLD_FALLBACK_LIBRARY_PATH DYLD_INSERT_LIBRARIES CUT_STUDIO_MEDIA_BIN
   export PATH="/usr/bin:/bin"
   exec "$python" -E -B "$root/media_toolchain.py" "$mode" "$3" "${port_args[@]}"
fi
unset CUT_STUDIO_MEDIA_BIN
# Do not trigger the macOS developer-tools installer stub at /usr/bin/python3.
python=''
for candidate in /opt/homebrew/bin/python3 /usr/local/bin/python3; do
   if [[ -x "$candidate" ]] && "$candidate" -B -c 'import sys; sys.exit(sys.version_info < (3, 10))' </dev/null 2>/dev/null; then
      python="$candidate"; break
   fi
done
if [[ -z "$python" ]]; then
   if verify_dir="$(/usr/bin/xcode-select -p 2>/dev/null)" && [[ -x "$verify_dir/usr/bin/python3" ]] &&
      "$verify_dir/usr/bin/python3" -B -c 'import sys; sys.exit(sys.version_info < (3, 10))' </dev/null 2>/dev/null; then
      python="$verify_dir/usr/bin/python3"
   fi
fi
if [[ -z "$python" ]]; then
   echo '[필수 없음] Python 3.10 이상 실행 파일. /opt/homebrew/bin 또는 /usr/local/bin의 python3이나 설치된 개발자 도구를 확인하세요.'
   echo '자동 설치나 다운로드는 하지 않았어요.'
   exit 1
fi
if [[ "${1:-}" == "--check-dependencies" ]]; then
   exec "$python" -B "$root/launcher_preflight.py" --detail
fi
if [[ "${1:-}" == "--parallel-test" ]]; then
   shift
   exec "$python" -B "$root/parallel_launcher.py" "$@"
fi
# Start a separate, foreground session on an OS-assigned loopback port.
# Never attach to, restart, or write into the ordinary running editor.
if [[ "${1:-}" == "--fractional-workspace" ]]; then
   if [[ "$#" -ne 2 || "$2" != /* || ! -d "$2" ]]; then
      echo '사용법: --fractional-workspace 기존전용폴더절대경로'
      exit 2
   fi
   parent="${2:A}"
   normal="${data:A}"
   private="$parent/.cut-studio-fractional"
   if [[ "$parent" == "$normal" || "$parent" == "$normal/"* || "$private" == "$normal" || -L "$private" ]]; then
      echo '일반 프로젝트 데이터와 별도의 폴더를 지정하세요.'
      exit 2
   fi
   if ! "$python" -I -B - "$parent" "$private" <<'FRACTIONAL_DIR'
import os, stat, sys

try:
    parent, private = sys.argv[1:]
    p = os.lstat(parent)
    if not stat.S_ISDIR(p.st_mode) or p.st_uid != os.geteuid() or p.st_mode & 0o022:
        raise PermissionError
    try:
        os.umask(0o077)
        os.mkdir(private, mode=0o700)
    except FileExistsError:
        pass
    d = os.lstat(private)
    if not stat.S_ISDIR(d.st_mode) or d.st_uid != os.geteuid() or stat.S_IMODE(d.st_mode) != 0o700:
        raise PermissionError
except OSError:
    sys.exit(1)
FRACTIONAL_DIR
   then
      echo '내 계정 소유의 전용 부모 폴더와 다른 계정이 접근할 수 없는 700 실험 폴더만 사용할 수 있어요.'
      exit 2
   fi
   export CUT_STUDIO_DATA="$private"
   export CUT_STUDIO_EXPERIMENTAL_FRACTIONAL=1
   exec "$python" -B "$root/server.py" --port 0
fi
expected="$(<"$root/VERSION")"
working() {
   /usr/bin/curl --noproxy '*' -fsS --max-time 1 "$url/api/health" 2>/dev/null \
     | "$python" -c 'import json,sys
try:
    d=json.load(sys.stdin)
    sys.exit(0 if d.get("app")=="cut-studio-unified" and d.get("version")==sys.argv[1] else 1)
except Exception:sys.exit(1)' "$expected"
}
if ! working; then
   "$python" -B "$root/launcher_preflight.py"
   mkdir -p "$data"
   lock="$data/.starting"
   if mkdir "$lock" 2>/dev/null; then
      trap 'rmdir "$lock" 2>/dev/null || true' EXIT
      : >> "$data/server.log"
      /usr/bin/nohup "$python" "$root/server.py" --port "$port" >> "$data/server.log" 2>&1 </dev/null &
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
