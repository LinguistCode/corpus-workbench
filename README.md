# Lexidion Lab

Lexidion Lab is a corpus analysis application for linguists. It works on your own corpora, on
your own computer. You need no programming, and your texts are never sent anywhere.

![The dashboard of Lexidion Lab with the demo corpus](app/static/manual/img/dashboard.webp)

- **Corpora**: build them from documents (`.txt`, `.docx`, `.pptx`, `.xlsx`, `.pdf`, `.html`), web pages or a CSV/TSV table. They are annotated in English or French with spaCy, or with unitok + TreeTagger following Sketch Engine's conventions. Sketch Engine exports can be imported as they are, with optional USAS semantic tags. Document metadata can be nested, and subcorpora are saved. A corpus moves between computers as a checked `.zip` archive.
- **Searching**: simple queries and CQL, with KWIC or sentence concordances, sorting, filtering and seeded random samples.
- **Analysis**: frequency and dispersion, word lists and n-grams, collocations (table, network, by group), keywords, comparison of groups (token-level and text-level tests), correspondence analysis and clustering, change over time, lexical diversity, lexicons, similar words, grammatical patterns and duplicate detection.
- **Qualitative coding**: code concordance lines or passages of whole documents, with inter-coder agreement.
- **Documented statistics**: every measure comes with its formula and its source in the [user manual](docs/manual/introduction.md). The manual is also in the app (*Help*) and attached as a PDF to each [release](https://github.com/LinguistCode/corpus-workbench/releases).

A demo corpus of 83 speeches by G. W. Bush and B. Obama (222,252 tokens) is included.

## Quick start

### Windows 10 and 11

1. Download `Lexidion-Setup-<version>.exe` from the [Releases](https://github.com/LinguistCode/corpus-workbench/releases) page.
2. Run it. The installer is not signed, so SmartScreen shows a warning: click *More info*, then *Run anyway*. No administrator rights are needed.
3. Open **Lexidion Lab** from the Start menu. The app updates itself from then on.

Details: [Installation](docs/manual/installation.md).

### Linux

You need git and [uv](https://docs.astral.sh/uv/) (`curl -LsSf https://astral.sh/uv/install.sh | sh`).

```bash
git clone https://github.com/LinguistCode/corpus-workbench.git ~/lexidion && cd ~/lexidion
uv venv --python 3.12
uv pip install -r requirements.txt -r requirements-build.txt \
  "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl" \
  "fr_core_news_sm @ https://github.com/explosion/spacy-models/releases/download/fr_core_news_sm-3.8.0/fr_core_news_sm-3.8.0-py3-none-any.whl"
mkdir -p ~/.local/share/Lexidion/data/corpora && cp -R data/corpora/us-presidents-demo ~/.local/share/Lexidion/data/corpora/
.venv/bin/python -m app.desktop --browser    # opens http://127.0.0.1:38765
```

### macOS

The steps are the same as on Linux. Install uv with `brew install uv` or with the command above, and copy the demo corpus to `~/Library/Application Support/Lexidion/data/corpora/` instead. These steps have not yet been run on a Mac.

On Linux and macOS, the app runs in your browser with the same features as on Windows, corpus creation included. To stop it, use *Settings › Quit the app*. Updates, file paths and TreeTagger are covered in [Linux and macOS](docs/manual/linux-macos.md).

### NAS or server (Docker)

Copy the repository folder (with `data/`) to the server and run `docker compose up -d`. The app is then at `http://<server>:8765`. Corpora are built on a computer and copied over, because the server only serves them. Reach the server through a VPN, never directly from the internet. Details: [Serving on a NAS or server](docs/manual/advanced.md#serving-lexidion-lab-on-a-nas-or-server-docker).

## Documentation

- [User manual](docs/manual/introduction.md): every tool, its options, how to read its results, and its statistics with references.
- [Command line and server](docs/manual/advanced.md) (manual appendix). More detail for developers is in [docs/source-and-server.md](docs/source-and-server.md).
- [Statistics: definitions and references](docs/statistics.md), [Sketch Engine annotation](docs/sketch-engine.md), [Metadata and nested documents](docs/metadata.md), [The Windows app](docs/windows-app.md).

## Development

The backend is FastAPI with NumPy and SciPy (`app/`), the interface is vanilla JavaScript (`app/static/`), and annotation is in `build_corpus.py` and `annotation/`.

```bash
uv pip install -r requirements-dev.txt
python -m playwright install chromium   # once, for the interface tests
python -m pytest
```

The tests cover the statistics against reference values, the CQL engine, the import pipelines, the interface (including WCAG contrast) and the manual. They run on Linux and Windows on GitHub Actions. See [docs/testing.md](docs/testing.md).

Lexidion Lab was called *Corpus Workbench* up to version 1.3.1. It was conceived and supervised by Aurélien Amet.

## Licence

The code is released under the GNU General Public License v3.0 ([LICENSE.md](LICENSE.md)). The user manual (`docs/manual/`) is released under the Creative Commons Attribution 4.0 International licence ([docs/manual/LICENSE](docs/manual/LICENSE)). Third-party components keep their own licences: see [docs/windows-app.md](docs/windows-app.md#7-what-is-inside).

Copyright (C) 2026 Aurélien Amet

This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or any later version. This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.
