#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Usage: ./build_index_linux.sh /path/to/corpus [folder-attribute] [metadata.csv]
set -e
cd "$(dirname "$0")"
[ -n "$1" ] || { echo "Usage: $0 /path/to/corpus [folder-attributes, e.g. author,work; default folder] [metadata.csv]"; exit 1; }
command -v uv >/dev/null || { echo "uv is not installed: https://docs.astral.sh/uv/"; exit 1; }
[ -d .venv ] || uv venv --python 3.12
uv pip install -q -r requirements-build.txt
uv pip install -q "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"
args=(--input "$1" --data data --folder-attr "${2:-folder}" --name "${CORPUS_NAME:-My corpus}" --n-process 4)
[ -n "$3" ] && args+=(--metadata "$3")
.venv/bin/python build_corpus.py "${args[@]}"
