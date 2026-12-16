# Appendix: command line and server

This appendix is for users who run the workbench from its source code (Linux, macOS, or Windows
without the installer), build corpora from the command line, or serve it from a NAS for a team. The
Windows app needs none of this.

## Running from the source code

The source code is on GitHub: <https://github.com/LinguistCode/corpus-workbench>. With Python 3.12
or later:

```bash
git clone https://github.com/LinguistCode/corpus-workbench.git
cd corpus-workbench
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
CORPUS_DATA=./data uvicorn app.main:app --port 8765
```

Then open <http://localhost:8765> in a browser. The scripts `run_linux.sh` and
`run_windows.bat` do the same with [uv](https://docs.astral.sh/uv/), which installs Python into the
project folder. The server listens on `127.0.0.1` only.

The data folder has the same layout everywhere (Windows app, source, NAS), so a corpus folder can
be copied from one to the other:

```
data/
├── corpora/<id>/          one folder per corpus
│   ├── index/             the index (columns, lexicons, meta.json, optional inverted index)
│   ├── subcorpora.json    saved subcorpora
│   ├── schema.json        metadata settings
│   ├── excluded.json      excluded documents
│   └── coding/            coding projects
├── lexicons/              saved lexicons
└── reference/             imported frequency lists (shared by all corpora)
```

## Building a corpus from the command line

Annotation needs spaCy and a model:

```bash
pip install -r requirements-build.txt
python -m spacy download en_core_web_sm      # or fr_core_news_sm, or a larger model
python -m annotation.usas --install-models   # PyMUSAS models, for semantic tags (optional)
```

The PyMUSAS models are unpacked into `models/usas/` rather than installed with pip: their packages
require PyMUSAS < 0.4, whose dependencies conflict with spaCy 3.8's.

### From files or web pages: `build_corpus.py`

```bash
python build_corpus.py --input ~/corpus --data data --name "Nineteenth-century novels" \
    --folder-attr author,work --metadata ~/corpus/metadata.csv --n-process 4
```

| Option | Meaning |
|---|---|
| `--input` | folder of documents (`.txt`, `.docx`, `.pptx`, `.xlsx`, `.pdf`, `.html`; searched recursively), one file per document |
| `--urls FILE`, `--depth 0\|1`, `--max-pages N`, `--delay S` | instead of `--input`: the web pages listed in FILE (one address per line, `#` for comments), with depth 1 the pages they link to on the same site, at most N pages (200), S seconds between two requests to a site (1); see [From web pages](corpora.md#from-web-pages) |
| `--data` | the app's data folder; the corpus goes to `data/corpora/<id>/` |
| `--name`, `--id` | display name, and folder name (default: derived from the name) |
| `--folder-attr` | attribute names of the sub-folder levels (`author,work`) |
| `--metadata` | CSV with a `file` column and any metadata columns |
| `--no-filename-dates` | do not read dates or years in file names |
| `--model`, `--n-process`, `--batch-size` | spaCy model and parallelism |
| `--pipeline treetagger --language en|fr --treetagger DIR --unitok DIR` | annotate with unitok + TreeTagger and Sketch Engine's conventions instead of spaCy |
| `--split-hyphens` | split hyphenated words as spaCy does by default (they are kept as one token otherwise, as in Sketch Engine) |
| `--no-inverted-index` | do not write the inverted index (searches are then slower on large corpora, results identical) |
| `--semantic-tags` | add USAS semantic tags (`sem`) after the build, with `--n-process` workers; see [Semantic tags](corpora.md#semantic-tags-usas) |

Building again with an existing name replaces that corpus's index and keeps its subcorpora.

### From Sketch Engine: `import_vertical.py`

```bash
python import_vertical.py --input corpus.vert --data data --name "Presidents (SkE)"
```

Options: `--columns` (default: detected; Sketch Engine exports are `word,tag,lempos`), `--tagset`
(`auto`, `tt-en`, `tt-fr`, `freeling-fr`), `--metadata`, `--folder-attr`, `--doc-struct` (the
structure that delimits documents, default `doc`), `--no-filename-dates`, `--unescape` /
`--no-unescape` (decode XML entities or not; default: detected), `--no-inverted-index`,
`--semantic-tags` and `--n-process`. Column names
for `--columns`: `word`, `tag`, `lemma`, `lempos`, `pos` (Universal POS, copied) and `_` (ignored). See [From Sketch Engine](corpora.md#from-sketch-engine).

### Comparing two annotations: `compare_indexes.py`

```bash
python compare_indexes.py data/corpora/my-corpus-tt corpus.vert
```

Aligns the tokens of two annotations of the same texts and reports token, tag, lemma and sentence
agreement, with the most frequent differences (`--top N`). See
[Comparing two annotations](corpora.md#comparing-two-annotations).

### Re-annotating a corpus: `reannotate.py`

```bash
python reannotate.py --source data/corpora/my-corpus --data data --name "My corpus (TreeTagger)" \
    --pipeline treetagger --language en --treetagger C:\TreeTagger --unitok D:\tools\unitok-4.0
```

Rebuilds the text of each document of `--source` and annotates it again with `--pipeline spacy` or
`--pipeline treetagger`, as a new corpus; with `--data`, the source's metadata settings, subcorpora
and excluded documents are copied to it. Other options as for `build_corpus.py` (`--model`,
`--n-process`, `--split-hyphens`, `--no-inverted-index`). See
[Re-annotating a corpus](corpora.md#re-annotating-a-corpus).

### Adding semantic tags later: `annotation.usas`

```bash
python -m annotation.usas data/corpora/<id>/index --n-process 4
```

Adds `sem` to an existing index (and to its inverted index, unless `--no-inverted-index`). The
language is the corpus's (`--language en|fr` to override). See
[Semantic tags](corpora.md#semantic-tags-usas).

### Adding the inverted index later

```bash
python -m app.invindex data/corpora/<id>
```

## Serving the workbench on a NAS or server (Docker)

The repository contains a `docker-compose.yml` that runs the server in the stock
`python:3.12-slim` image (available for ARM64 and x86-64), and a `Dockerfile` with
`docker-compose.build.yml` for a self-contained image.

1. Copy the project folder, with `data/`, to the server (e.g. `/volume1/docker/corpusapp`).
2. Create a Docker Compose project from that folder with `docker-compose.yml`, and start it. The
   first start installs the Python packages (needs internet, about a minute).
3. Open `http://<server-address>:8765`.

Corpora are built on a laptop and copied to the server: the server only serves indexes. To update a
corpus, rebuild it with the same name, copy its `index` folder over the old one and restart the
container; saved subcorpora are kept.

> [!WARNING]
> Do not expose the port to the internet. Reach the server through a VPN (Tailscale, WireGuard).
> `CORPUS_PASSWORD` adds a simple browser login, which is not a substitute for a VPN.

A 10-million-token corpus takes about 0.3 GB of memory once loaded, about 0.4 GB after heavy
analyses (similar words, duplicates), with short peaks of about 0.9 GB while they run.

## Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `CORPUS_DATA` | `data/` next to `app/` | the data folder |
| `CORPUS_PASSWORD` | empty (no login) | a password for a browser login (any user name) |
| `CORPUS_MAX_LOADED` | 3 | number of corpora kept in memory at once (the least recently used is unloaded) |
| `CORPUS_JOBS` | off | `1` lets the interface create, import, rename and delete corpora (always on in the Windows app; off by default on a server, so that a shared deployment stays read-only) |
| `CORPUS_CONFIG` | the data folder | where `settings.json` (TreeTagger and unitok folders) is kept |
| `CORPUS_DESKTOP` | off | set by the Windows app |
| `MALLOC_MMAP_THRESHOLD_` | (system) | set in the compose files so that memory freed after an analysis returns to the system |

## Tests

The repository has an automated test suite (`pytest`), run on every change on GitHub. It checks the
statistics against reference values, the CQL engine, the import pipelines, the user interface in
light and dark themes (including colour contrast), and this manual (links, references, formulas and
images):

```bash
pip install -r requirements-dev.txt
python -m pytest
```
