#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
file=Assets/StreamingAssets/4sj_headshot.4dv
hash=bfc7057ed900e77f3cc7ca4cfb6356c0d4a5c6237af84a47c64db6fbb3f665d7
check(){ echo "$hash  $1" | shasum -a 256 -c -; }
if [[ -f "$file" ]]; then check "$file"; exit; fi
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
curl -fL --retry 3 https://github.com/DolbyWu/100-days-of-eye-tracking/releases/download/day-041-azure/4sj_headshot.4dv -o "$tmp"
check "$tmp"
mv "$tmp" "$file"
