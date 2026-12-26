#!/bin/bash
# Times prebuilt programs on a second Mac that has nothing but macOS and python3. Copy run.py, this file and
# the folder out/bin into one directory and run it there, when nothing else runs. At most 10 minutes; it writes
# only below that directory and installs nothing.
set -eu
cd "$(dirname "$0")"
export BENCH_OUT="$PWD/out" PYTHONDONTWRITEBYTECODE=1
chmod +x out/bin/*
label=${1:-mac-2}
[ $# = 0 ] || shift
exec /usr/bin/python3 run.py wall --machine "$label" --rounds 30 --max-seconds 400 \
  --configs rust,rust-checked,blood,rattle-o3,rattle-o3-whole "$@"
