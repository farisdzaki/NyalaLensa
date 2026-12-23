#!/bin/zsh
cd "$(dirname "$0")" || exit 1

PIDS=$(lsof -tiTCP:8765 -sTCP:LISTEN 2>/dev/null)
if [ -n "$PIDS" ]; then
  echo "Menghentikan server lama di port 8765..."
  echo "$PIDS" | xargs kill -9
  sleep 0.5
fi

echo "Menyalakan Murup v1.4..."
exec python3 -u app.py
