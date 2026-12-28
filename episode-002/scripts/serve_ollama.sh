#!/usr/bin/env bash
# Separate copy of Ollama (ollama-local/, not in Git) on port 11435.
# Does not touch the system Ollama (11434). Usage: scripts/serve_ollama.sh
# Source: github.com/ollama/ollama/releases v0.40.25, ollama-linux-amd64.tar.zst
# sha256 48dae470e2cf4a5d42d36dcf8a9364facef4bd277bf2a7a5e7518a9991d4ef99
set -euo pipefail
root="$(cd "$(dirname "$0")/../ollama-local" && pwd)"
export OLLAMA_HOST=127.0.0.1:11435 OLLAMA_MODELS="$root/models" OLLAMA_NOPRUNE=1 OLLAMA_NO_CLOUD=1
exec "$root/app/bin/ollama" serve
