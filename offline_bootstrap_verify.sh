#!/bin/zsh -f
# Read-only verification on stock macOS, before trusting or executing runtime.
# Trusted verifier and expected index SHA must come from operator, out of band.
set -euo pipefail
export PATH=/usr/bin:/bin
export LC_ALL=C
unset CDPATH DYLD_LIBRARY_PATH DYLD_FALLBACK_LIBRARY_PATH DYLD_INSERT_LIBRARIES
fail() { print -u2 -r -- 'OFFLINE_BOOTSTRAP_VERIFICATION_REFUSED'; exit 1; }
[[ $# == 3 && "$(uname -s)" == Darwin ]] || fail
root="$1"; index="$2"; expected="$3"
[[ "$root" == /* && "$root" == "${root:A}" && -d "$root" && ! -L "$root" ]] || fail
[[ "$index" == /* && "$index" == "${index:A}" && -f "$index" && ! -L "$index" && "$index" != "$root/"* ]] || fail
[[ "$expected" =~ '^[0-9a-f]{64}$' ]] || fail
uid="$(/usr/bin/id -u)"
[[ "$(/usr/bin/stat -f '%u %Lp' "$root")" == "$uid 700" ]] || fail
indexmeta="$(/usr/bin/stat -f '%u %Lp %l %z' "$index")" || fail
read -r owner mode links bytes <<< "$indexmeta"
[[ "$owner" == "$uid" && "$mode" == 600 && "$links" == 1 ]] || fail
(( bytes > 0 && bytes <= 33554432 )) || fail
hash_file() {
  local got
  got="$(/usr/bin/shasum -a 256 "$1")" || return 1
  print -r -- "${got%% *}"
}
[[ "$(hash_file "$index")" == "$expected" ]] || fail
[[ "$(/usr/bin/tail -c 1 "$index" | /usr/bin/od -An -tu1 | /usr/bin/tr -d '[:space:]')" == 10 ]] || fail
typeset -A kinds hashes modes sizes seen
integer rows=0 files=0 directories=0 total=0
{
  IFS= read -r format || fail
  [[ "$format" == cut-studio-private-boot-index-v1 ]] || fail
  while IFS=$'\t' read -r kind digest mode size rel; do
    # Canonical safe relative name; shell never evaluates the index.
    [[ -n "$rel" && "${#rel}" -le 1024 && "$rel" != /* && "$rel" != *\\* &&
       "$rel" != *[[:cntrl:]]* && "/$rel/" != */./* && "/$rel/" != */../* && "$rel" != *//* && "$rel" != */ ]] || fail
    (( ! ${+kinds[$rel]} && rows < 40700 )) || fail
    [[ "$size" =~ '^(0|[1-9][0-9]{0,10})$' ]] || fail
    if [[ "$kind" == f ]]; then
      [[ "$digest" =~ '^[0-9a-f]{64}$' && ( "$mode" == 600 || "$mode" == 700 ) ]] || fail
    else
      [[ "$kind" == d && "$digest" == - && "$mode" == 700 && "$size" == 0 ]] || fail
    fi
    kinds[$rel]="$kind"; hashes[$rel]="$digest"; modes[$rel]="$mode"; sizes[$rel]="$size"
    (( ++rows ))
  done
} < "$index"
(( rows > 0 )) || fail
# No symlink traversal; glob includes dotfiles, not symlink directory targets.
entries=( "$root"/**/*(DN) )
(( ${#entries} == rows )) || fail
for p in "${entries[@]}"; do
  rel="${p#$root/}"
  (( ${+kinds[$rel]} && ! ${+seen[$rel]} )) || fail
  [[ ! -L "$p" ]] || fail
  if [[ "${kinds[$rel]}" == d ]]; then
    [[ -d "$p" && "$(/usr/bin/stat -f '%u %Lp' "$p")" == "$uid 700" ]] || fail
    (( ++directories ))
  else
    [[ -f "$p" ]] || fail
    before="$(/usr/bin/stat -f '%u %Lp %l %z %d %i %m %c' "$p")" || fail
    read -r owner mode links bytes remainder <<< "$before"
    [[ "$owner" == "$uid" && "$mode" == "${modes[$rel]}" && "$links" == 1 && "$bytes" == "${sizes[$rel]}" ]] || fail
    total=$((total+bytes))
    (( total <= 8658092032 )) || fail
    [[ "$(hash_file "$p")" == "${hashes[$rel]}" ]] || fail
    [[ "$(/usr/bin/stat -f '%u %Lp %l %z %d %i %m %c' "$p")" == "$before" ]] || fail
    (( ++files ))
  fi
  seen[$rel]=1
done
# Recheck index hash and inventory after reading all pinned file bytes.
[[ "$(hash_file "$index")" == "$expected" && "$(/usr/bin/stat -f '%u %Lp' "$root")" == "$uid 700" ]] || fail
entries=( "$root"/**/*(DN) )
(( ${#entries} == rows )) || fail
for p in "${entries[@]}"; do
  rel="${p#$root/}"
  (( ${+seen[$rel]} )) || fail
  [[ ! -L "$p" ]] || fail
done
print -r -- "{\"format\":\"cut-studio-private-boot-index-v1\",\"inventoryVerified\":true,\"files\":$files,\"directories\":$directories,\"runtimeExecuted\":false,\"independentRuntimeVerified\":false,\"redistributionRightsVerified\":false}"
