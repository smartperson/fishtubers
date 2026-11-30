#!/usr/bin/env bash
# Render tools/og-card.html to docs/og.png (1200x630) via a throwaway local server.
set -euo pipefail
cd "$(dirname "$0")/.."
PORT=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')
python3 -m http.server "$PORT" --bind 127.0.0.1 >/dev/null 2>&1 &
SERVER=$!
trap 'kill $SERVER 2>/dev/null' EXIT
for _ in $(seq 50); do python3 -c "import socket; socket.create_connection(('127.0.0.1',$PORT),0.1)" 2>/dev/null && break; done
google-chrome --headless=new --disable-gpu --hide-scrollbars --virtual-time-budget=5000 \
  --window-size=1200,630 --screenshot="$PWD/docs/og.png" \
  "http://127.0.0.1:$PORT/tools/og-card.html" >/dev/null 2>&1
