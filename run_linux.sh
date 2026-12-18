#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Start the corpus app on this PC, then open http://localhost:8765
set -e
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "uv is not installed: https://docs.astral.sh/uv/"; exit 1; }
[ -d data/corpora ] || [ -f data/index/meta.json ] || { echo "No corpus yet. Run ./build_index_linux.sh first."; exit 1; }
[ -d .venv ] || uv venv --python 3.12
uv pip install -q -r requirements.txt
(sleep 3 && xdg-open http://localhost:8765 >/dev/null 2>&1 || true) &
CORPUS_DATA="$PWD/data" MALLOC_MMAP_THRESHOLD_=131072 exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8765
