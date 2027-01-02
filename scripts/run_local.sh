#!/usr/bin/env bash
# Runs BanglaBot on this computer only: the model, the search and the chat page.
# Usage: MODEL_FILE=/path/to/model.gguf scripts/run_local.sh        Stop with Ctrl+C.
# Needs: llama-server (llama.cpp) and Node. LAW_DIR may point to a staging/ folder with law text.
set -euo pipefail
cd "$(dirname "$0")/.."
MODEL_FILE="${MODEL_FILE:?Set MODEL_FILE to a .gguf model file}"
MODEL_PORT="${MODEL_PORT:-8080}"
export PORT="${PORT:-5001}" HOST=127.0.0.1

if [ -n "${LAW_DIR:-}" ]; then
  EXTRA_KNOWLEDGE_FILES="$(ls "$LAW_DIR"/*/rag_chunks.jsonl "$LAW_DIR"/constitution/retrieval_candidates.jsonl 2>/dev/null | paste -sd, -)"
  export EXTRA_KNOWLEDGE_FILES
fi

[ -d backend/node_modules ] || npm ci --prefix backend
[ -d ui-client/node_modules ] || npm ci --prefix ui-client
npm run build --prefix backend
npm run build --prefix ui-client

# The search index is made before the model starts, so the two never need memory together.
export SEMANTIC_DIR="${SEMANTIC_DIR:-$PWD/.local/search}"
node backend/dist/src/buildIndex.js

llama-server -m "$MODEL_FILE" --host 127.0.0.1 --port "$MODEL_PORT" -c 4096 -np 1 -ngl 99 --jinja &
trap 'kill $(jobs -p) 2>/dev/null' EXIT
export BANGLABOT_ENDPOINT="http://127.0.0.1:$MODEL_PORT/v1/chat/completions"
export BANGLABOT_MODEL="$(basename "$MODEL_FILE" .gguf)"
export MODEL_TIMEOUT_MS="${MODEL_TIMEOUT_MS:-240000}" MAX_ANSWER_TOKENS="${MAX_ANSWER_TOKENS:-600}"
until curl -sf "http://127.0.0.1:$MODEL_PORT/health" >/dev/null; do
  kill -0 %1 2>/dev/null || { echo "The model server stopped."; exit 1; }
  sleep 1
done
echo "Open http://localhost:$PORT"
node backend/dist/server.js
