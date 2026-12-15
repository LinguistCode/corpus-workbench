# Packaging

## Windows app

What users get and how they use it: [docs/windows-app.md](../docs/windows-app.md).

**Build** (on Windows, with any Python ≥ 3.10 to run the script and
[Inno Setup 6](https://jrsoftware.org/isinfo.php) for the installer):

```bat
python packaging\windows\build.py --installer
```

This writes `build\windows\app\` (the program folder) and
`build\windows\CorpusWorkbench-Setup-<version>.exe`. The version is `__version__` in
`app/__init__.py`. GitHub Actions does the same on every push and pull request
(`.github/workflows/windows.yml`), then installs the result silently, runs
`packaging/windows/smoke_test.py` against the installed app, opens the window once
(`CorpusWorkbench.pyw --self-test`: the page loads, reaches the server, the fonts load and the file
dialogs are available), uninstalls, and keeps the installer as the run's artifact. Pushing a tag
`v<version>` (equal to `app.__version__`) also publishes it, with the PDF manual, as a GitHub
release; if the release was already published on GitHub (which creates the tag), the two files are
added to it and its title and notes are kept. To (re)attach them to an existing release, run the
`windows` workflow by hand (*Actions → windows → Run workflow*) with that release's tag: it builds
and tests the tag's code and uploads the two files.

**How it is put together** (`packaging/windows/build.py`):

| Part | What | Why |
|---|---|---|
| Interpreter | CPython 3.14.11 for Windows x64, from the Python Software Foundation's NuGet package `python` (SHA-256 checked) | A complete, relocatable Python with pip, whose `python.exe`/`pythonw.exe` are signed by the PSF. Unlike a frozen executable (PyInstaller), spaCy's multiprocessing and plugin registries work unchanged, and antivirus programs do not flag a custom boot loader. |
| Packages | `packaging/windows/requirements.txt`: exact versions, spaCy models included | Reproducible builds; regenerate with the command below. |
| Launcher | `CorpusWorkbench.pyw` → `app/desktop.py`, started by the shortcut as `pythonw.exe -E -s -X utf8` | No console window; `-E -s` ignore `PYTHON*` variables and user site-packages of other Python installations; `-X utf8` makes UTF-8 the default encoding whatever the Windows code page. Child processes (builds, unitok) get the same options. |
| Window | pywebview 6 on the Edge WebView2 runtime; default browser as fallback | A real application window, native file dialogs, downloads through a Save dialog. |
| Installer | Inno Setup 6, per user, no administrator rights | Start-menu entry, optional desktop shortcut, clean update and uninstall; user data untouched. |
| Demo corpus | `data/corpora/us-presidents-demo` | See below. |

The installer is **not code-signed** (decision of 2026-12-15), so SmartScreen warns on first run.
Options for later: the SignPath Foundation's free certificates for open-source projects (needs an
OSI licence in the repository, a code-signing policy page and manual approval of each release), or
a commercial OV certificate. Microsoft's Artifact Signing (formerly Trusted Signing) issues public
certificates to individual developers only in the USA and Canada (organisations: also EU and UK).

**Regenerating requirements.txt** after changing a dependency (from any system):

```bash
pip install --dry-run --ignore-installed --report report.json --platform win_amd64 \
    --python-version 3.14 --implementation cp --only-binary=:all: --target /tmp/x \
    -r requirements.txt "spacy>=3.8,<3.9" "pythonnet>=3.0" bottle typing_extensions \
    "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl" \
    "fr_core_news_sm @ https://github.com/explosion/spacy-models/releases/download/fr_core_news_sm-3.8.0/fr_core_news_sm-3.8.0-py3-none-any.whl"
```

then write one `name==version` line per entry of `report.json` (the models as URLs) and add
`pywebview` and `proxy_tools` (an sdist, which `--only-binary` cannot resolve). To move to another
Python, change `PYTHON_VERSION` and `PYTHON_SHA256` in `build.py` (the hash of
`https://api.nuget.org/v3-flatcontainer/python/<version>/python.<version>.nupkg`) and
`python-version` in the workflow.

## Demo corpus

The corpus shipped with the app is committed as `data/corpora/us-presidents-demo`; the Windows
build copies it and adds its inverted index. `packaging/make_demo_corpus.py OUT --no-inverted-index`
made it from the full sample corpus (3,326 speeches; not in the public repository), without
re-annotating: for each
president and year of his presidency, 5 speeches drawn without replacement with
`numpy.random.default_rng(2026)` (all of them when a year has fewer), Bush 2001–2008 and Obama
2009–2017. This gives 83 speeches (Obama, January 2017: 3); the single Obama document filed under
2008 and all Trump speeches are excluded. Tokens, annotation, sentence boundaries and document
metadata are copied unchanged (checked token by token in `tests/test_demo_corpus.py`); lexicon
ids are renumbered; the metadata settings and the Bush and Obama subcorpora are kept. The rule,
seed and source are recorded under `sample` in the demo's `meta.json`. The script is
deterministic: with the full corpus present, `tests/test_demo_corpus.py` checks that it
reproduces the committed files byte for byte and that every document is copied token by token.
