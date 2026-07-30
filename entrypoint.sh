#!/bin/sh
set -eu

DATA_PATH="${DATA_DIR:-/data}"
mkdir -p "$DATA_PATH"
chown -R bot:bot "$DATA_PATH"

exec su -s /bin/sh bot -c "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"
