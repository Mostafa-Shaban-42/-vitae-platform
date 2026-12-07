#!/usr/bin/env bash
set -e

cd "$(dirname "$0")/.."
export PATH="/opt/homebrew/opt/postgresql@16/bin:$PATH"
source .venv/bin/activate

trap 'kill 0' SIGINT SIGTERM EXIT

echo "🚀 Starting VITAE Outbox Relay..."
python3 -m app.outbox.relay &

echo "⚙️  Starting VITAE Dramatiq Worker..."
dramatiq app.workers.outbox_tasks --processes 1 --threads 4 &

echo "🌐 Starting VITAE FastAPI Server on http://127.0.0.1:8000 ..."
uvicorn app.main:app --reload