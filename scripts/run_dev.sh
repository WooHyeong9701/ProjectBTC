#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/../backend"

if [ -f ../.venv/bin/activate ]; then
  # shellcheck disable=SC1091
  source ../.venv/bin/activate
fi

python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
