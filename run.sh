#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
if [[ ! -x "$ROOT/.venv/bin/python" ]]; then
  echo "Run bash install.sh first."
  exit 1
fi
exec "$ROOT/.venv/bin/python" "$ROOT/app/app.py" "$@"
