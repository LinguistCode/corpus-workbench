# Linux and macOS

There is no installer for Linux or macOS. You run the same program as the Windows application
from its source code, with the same features, including the creation of corpora from the
**Corpora** page; it opens in your web browser instead of its own window. A terminal is needed
three times: to install, to start and to update.

## Installing

**Prerequisites**

| Tool | Linux (Ubuntu, Debian, Fedora…) | macOS (Apple silicon or Intel) |
|---|---|---|
| git | `sudo apt install git` (Fedora: `sudo dnf install git`) | type `git` in Terminal: macOS offers to install the Command Line Tools |
| [uv](https://docs.astral.sh/uv/) | `curl -LsSf https://astral.sh/uv/install.sh \| sh` | the same command, or `brew install uv` |

Close and reopen the terminal after installing uv. uv downloads Python 3.12 into the program
folder; nothing is installed system-wide.

**The program, its Python packages and the spaCy models** (English and French, as in the Windows
application):

```bash
cd ~
git clone https://github.com/LinguistCode/corpus-workbench.git lexidion
cd lexidion
uv venv --python 3.12
uv pip install -r requirements.txt -r requirements-build.txt \
  "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl" \
  "fr_core_news_sm @ https://github.com/explosion/spacy-models/releases/download/fr_core_news_sm-3.8.0/fr_core_news_sm-3.8.0-py3-none-any.whl"
```

The models are installed from their addresses because `python -m spacy download` needs pip, which
uv's environments do not contain. For [semantic tags](corpora.md#semantic-tags-usas) (optional):

```bash
.venv/bin/python -m annotation.usas --install-models
```

**The demo corpus** (see [the tour](tour.md)) is not copied by itself, as it is on Windows. To
copy it into your data folder:

```bash
# Linux
mkdir -p ~/.local/share/Lexidion/data/corpora
cp -R data/corpora/us-presidents-demo ~/.local/share/Lexidion/data/corpora/
# macOS
mkdir -p ~/Library/Application\ Support/Lexidion/data/corpora
cp -R data/corpora/us-presidents-demo ~/Library/Application\ Support/Lexidion/data/corpora/
```

## Starting and closing

```bash
cd ~/lexidion
.venv/bin/python -m app.desktop --browser
```

Your default browser opens the application at <http://127.0.0.1:38765>; if it does not, open
that address yourself. Leave the terminal open while you work.

Closing the browser tab does not stop the application: use **Quit the app** at the bottom of
**Corpora › Settings**, or press <kbd>Ctrl</kbd>+<kbd>C</kbd> in the terminal. Starting it again
while it runs reopens it in the browser. Like the Windows application, it listens on
`127.0.0.1` only, so nobody else on your network can reach it.

## Differences from the Windows application

- **No Browse… buttons.** Paste the full path of a folder or file into the field instead. In the
  macOS Finder, select the item and press <kbd>⌥</kbd>+<kbd>⌘</kbd>+<kbd>C</kbd>
  (*Copy as Pathname*). In GNOME Files or Dolphin, <kbd>Ctrl</kbd>+<kbd>L</kbd> shows the path of
  the open folder; dragging an item into a terminal also writes its path.
- **Data folder:** `~/.local/share/Lexidion/data` (Linux, or `$XDG_DATA_HOME/Lexidion/data`),
  `~/Library/Application Support/Lexidion/data` (macOS). It can be changed in
  **Corpora › Settings**, as described in [Installation](installation.md#where-your-data-is-kept).
  Its layout is the same on every system, so corpora and their `.zip` archives move between them.
- **Updates:** the **Updates** box says when a new version exists but cannot install it: see
  [Updating](#updating).
- **TreeTagger** (optional): give its archives in **Corpora › Settings**, as on Windows,
  choosing the Linux or macOS version on the TreeTagger site.

## Updating

Quit the application, then, in a terminal:

```bash
cd ~/lexidion && git pull
uv pip install -r requirements.txt -r requirements-build.txt
```

Your corpora and settings are in the data folder, not in the program folder, so they are kept.

> [!NOTE]
> These steps were run on Ubuntu 24.04. On macOS, only the availability of every Python package
> for Apple silicon and Intel processors has been checked; the steps have not yet been run on a
> Mac. The interface is tested in Chromium-based browsers (Chrome, Edge); it should work in
> Firefox and Safari, which are not tested automatically.
