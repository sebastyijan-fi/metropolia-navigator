#!/bin/bash
# One-command start for Linux (x86-64). Needs python3, curl and zstd.
# Everything is kept inside this folder: Ollama and the model in ollama/, the Python packages in venv/.
# Delete the folder and it is all gone. No sudo, nothing installed system-wide.
set -e
cd "$(dirname "$0")"
MODEL="${LLM_MODEL:-gemma3:4b}"

# Our own Ollama on its own port, so it does not clash with one that is already installed.
export OLLAMA_HOST=127.0.0.1:11500
export OLLAMA_MODELS="$PWD/ollama/models"
export OLLAMA_CONTEXT_LENGTH=8192

if [ ! -x ollama/bin/ollama ]; then
  echo "Downloading Ollama into ./ollama (about 1.6 GB)..."
  mkdir -p ollama
  curl -fL https://ollama.com/download/ollama-linux-amd64.tar.zst | zstd -d | tar -x -C ollama
fi

ollama/bin/ollama serve > ollama/serve.log 2>&1 &
trap "kill $!" EXIT          # stop Ollama when the app stops
sleep 3
ollama/bin/ollama pull "$MODEL"   # skipped quickly if the model is already here

[ -d venv ] || python3 -m venv venv
venv/bin/pip install -q -r requirements.txt

LLM_MODEL="$MODEL" LLM_BASE_URL="http://$OLLAMA_HOST/v1" venv/bin/python app.py
