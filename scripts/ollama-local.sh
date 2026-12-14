#!/bin/sh
# Run in a child process so the caller's shell and global Ollama settings stay intact.
set -eu
cd "$(dirname "$0")/.."
base="$PWD/.local/ollama"
export HOME="$base/home" TMPDIR="$base/tmp" OLLAMA_MODELS="$base/models"
export OLLAMA_HOST=127.0.0.1:11439 OLLAMA_NO_CLOUD=1 OLLAMA_NUM_PARALLEL=1
export OLLAMA_CONTEXT_LENGTH=8192 OLLAMA_KEEP_ALIVE=5m
export XDG_CACHE_HOME="$base/cache" XDG_CONFIG_HOME="$base/config"
mkdir -p "$HOME" "$TMPDIR" "$OLLAMA_MODELS" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
case "${1:-}" in
  serve) exec "$base/bin/ollama" serve ;;
  pull) exec "$base/bin/ollama" pull qwen3:4b ;;
  list) exec "$base/bin/ollama" list ;;
  stop) exec "$base/bin/ollama" stop qwen3:4b ;;
  *) echo 'Usage: sh scripts/ollama-local.sh serve|pull|list|stop' >&2; exit 2 ;;
esac
