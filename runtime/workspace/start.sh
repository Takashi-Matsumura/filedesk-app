#!/bin/bash
# 作業環境の起動。中継へのソケットを 127.0.0.1:8110 につなぎ、Web アプリ用の窓口（desk.py）と OpenCode を起動する
set -euo pipefail
: "${OPENCODE_PASSWORD:?}"; cd /work
[ -d .git ] || git init -q
socat TCP-LISTEN:8110,bind=127.0.0.1,fork,reuseaddr UNIX-CONNECT:/run/gate/gate.sock &
python3 -I /opt/qwen/desk.py &
exec opencode serve --hostname 127.0.0.1 --port 4096
