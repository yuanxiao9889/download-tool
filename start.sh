#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

PORT="${1:-5173}"

find_python() {
  if command -v python3 >/dev/null 2>&1; then echo "python3"; return; fi
  if command -v python >/dev/null 2>&1; then echo "python"; return; fi
  echo ""
}

PYBIN="$(find_python)"
if [ -z "$PYBIN" ]; then
  echo "未检测到 Python，请先安装 Python3" >&2
  exit 1
fi

if [ ! -f ".venv/bin/python" ]; then
  "$PYBIN" -m venv .venv
fi

VENVPY=".venv/bin/python"
if [ ! -f "$VENVPY" ]; then
  echo "虚拟环境创建失败" >&2
  exit 1
fi

"$VENVPY" -m pip install --upgrade pip >/dev/null
if [ -f "requirements.txt" ]; then
  "$VENVPY" -m pip install -r requirements.txt
fi

test_port() {
  python - "$1" <<'PY'
import sys,socket
p=int(sys.argv[1])
s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
try:
    s.bind(('',p))
    s.close()
    print("OK")
except OSError:
    print("BUSY")
PY
}

FREE="$PORT"
if [ "$(test_port "$FREE")" = "BUSY" ]; then
  for p in $(seq $((PORT+1)) $((PORT+50))); do
    if [ "$(test_port "$p")" = "OK" ]; then FREE="$p"; break; fi
  done
fi
export PORT="$FREE"

echo "启动服务器: http://127.0.0.1:${FREE}/"
if command -v xdg-open >/dev/null 2>&1; then xdg-open "http://127.0.0.1:${FREE}/" >/dev/null 2>&1 || true; fi
if command -v open >/dev/null 2>&1; then open "http://127.0.0.1:${FREE}/" >/dev/null 2>&1 || true; fi

exec "$VENVPY" app.py
