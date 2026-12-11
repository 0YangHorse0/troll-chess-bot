#!/usr/bin/env bash
# Скачивает Stockfish 19 для Linux x86-64 в папку engine/
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p engine
curl -L -o engine/sf.tar.gz \
  https://github.com/official-stockfish/Stockfish/releases/download/sf_19/stockfish-linux-x86-64-universal.tar.gz
tar xzf engine/sf.tar.gz -C engine
rm engine/sf.tar.gz
echo "Готово: engine/stockfish/stockfish-linux-x86-64-universal"
