#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Build the Windows app folder (and, with --installer, the setup program).

    python packaging/windows/build.py [--out build/windows] [--installer]

Steps
  1. Python: the official CPython for Windows published by the Python Software Foundation as the
     NuGet package "python" (a complete, relocatable interpreter with pip and without tkinter),
     checked against the SHA-256 below, unpacked to <out>/app/python.
  2. Packages: packaging/windows/requirements.txt (exact versions: FastAPI, NumPy, SciPy, spaCy,
     en_core_web_sm, fr_core_news_sm, pywebview), installed with that interpreter's pip.
  3. The app: app/, annotation/, the three command-line scripts, docs, the launcher
     Lexidion.pyw and its icon; the PyMUSAS models (USAS semantic tags, English and
     French), unpacked into models/usas by annotation/usas.py (checked against their SHA-256).
  4. The demo corpus (data/corpora/us-presidents-demo, made by packaging/make_demo_corpus.py)
     with its inverted index, in <out>/app/demo.
  5. Trimming (C headers, import libraries, the test suites of NumPy and SciPy) and byte-compiling
     everything for this interpreter, so that the first start is not slowed down.
  6. With --installer: Inno Setup 6 (ISCC.exe) compiles installer.iss into
     <out>/Lexidion-Setup-<version>.exe.

Steps 1, 2, 5 and 6 need Windows; on other systems --stage-only does 3 and 4 (used by the tests).
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PYTHON_VERSION = "3.14.11"
PYTHON_URL = f"https://api.nuget.org/v3-flatcontainer/python/{PYTHON_VERSION}/python.{PYTHON_VERSION}.nupkg"
PYTHON_SHA256 = "8a4fa1ea5416120d30b6488ac4757cd0ccca3f132e3b7da22d696ccad30090ae"
APP_FILES = ["build_corpus.py", "import_vertical.py", "compare_indexes.py", "reannotate.py", "README.md", "LICENSE.md"]
APP_DIRS = ["app", "annotation", "docs"]
TRIM = ["python/include", "python/libs", "python/Lib/ensurepip", "python/Lib/site-packages/numpy/_core/tests",
        "python/Lib/site-packages/numpy/tests"]
DEMO_ID = "us-presidents-demo"
MANUAL_PDF = ROOT / "app" / "static" / "manual" / "lexidion-manual.pdf"   # docs/manual/pdf.py
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache")


def version() -> str:
    text = (ROOT / "app" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__ = "([^"]+)"', text).group(1)


def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], check=True, **kw)


def fetch_python(dest: Path, cache: Path):
    cache.mkdir(parents=True, exist_ok=True)
    pkg = cache / f"python.{PYTHON_VERSION}.nupkg"
    if not pkg.exists():
        print(f"Downloading {PYTHON_URL}", flush=True)
        urllib.request.urlretrieve(PYTHON_URL, pkg)
    digest = hashlib.sha256(pkg.read_bytes()).hexdigest()
    if digest != PYTHON_SHA256:
        pkg.unlink()
        sys.exit(f"SHA-256 mismatch for {pkg.name}: {digest}")
    with zipfile.ZipFile(pkg) as z:
        for m in z.infolist():
            if m.filename.startswith("tools/") and not m.is_dir():
                target = dest / m.filename[len("tools/"):]
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(m) as src, open(target, "wb") as out:
                    shutil.copyfileobj(src, out)


def stage_app(app: Path):
    for d in APP_DIRS:
        shutil.copytree(ROOT / d, app / d, ignore=IGNORE, dirs_exist_ok=True)
    for f in APP_FILES:
        shutil.copy2(ROOT / f, app / f)
    shutil.copy2(HERE / "Lexidion.pyw", app / "Lexidion.pyw")
    (app / "packaging" / "windows").mkdir(parents=True, exist_ok=True)
    shutil.copy2(HERE / "lexidion.ico", app / "packaging" / "windows" / "lexidion.ico")


def stage_demo(app: Path, python: str):
    """The committed demo corpus (packaging/make_demo_corpus.py), with its inverted index."""
    out = app / "demo" / "corpora" / DEMO_ID
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "data" / "corpora" / DEMO_ID, out, ignore=shutil.ignore_patterns("*.inv.npy", "*.invoff.npy"))
    run([python, "-E", "-s", "-X", "utf8", "-m", "app.invindex", out], cwd=ROOT)


def trim(app: Path):
    for rel in TRIM:
        shutil.rmtree(app / rel, ignore_errors=True)
    sp = app / "python" / "Lib" / "site-packages"
    for tests in sorted(sp.glob("scipy/**/tests"), key=lambda p: -len(p.parts)):
        shutil.rmtree(tests, ignore_errors=True)
    for cache in app.rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=ROOT / "build" / "windows")
    p.add_argument("--installer", action="store_true", help="also compile the setup program (Inno Setup 6)")
    p.add_argument("--iscc", default=None, help="path of ISCC.exe (default: found in PATH or Program Files)")
    p.add_argument("--stage-only", action="store_true", help="only copy the app and make the demo corpus")
    a = p.parse_args(argv)

    app = a.out / "app"
    if app.exists():
        shutil.rmtree(app)
    app.mkdir(parents=True)
    if a.stage_only:
        stage_app(app)
        stage_demo(app, sys.executable)
        return
    if os.name != "nt":
        sys.exit("The Windows app is built on Windows (use --stage-only elsewhere)")
    if not MANUAL_PDF.is_file():
        sys.exit("No PDF of the user manual: run python docs/manual/pdf.py first")
    fetch_python(app / "python", a.out / "cache")
    py = app / "python" / "python.exe"
    run([py, "-E", "-s", "-m", "pip", "install", "--no-warn-script-location", "--disable-pip-version-check",
         "--no-compile", "-r", HERE / "requirements.txt"])
    run([py, "-E", "-s", "-m", "pip", "check"])
    stage_app(app)
    run([py, "-E", "-s", "-X", "utf8", "-m", "annotation.usas", "--install-models"], cwd=app)
    stage_demo(app, str(py))
    trim(app)
    run([py, "-E", "-s", "-m", "compileall", "-q", "-j", "0", app])
    size = sum(f.stat().st_size for f in app.rglob("*") if f.is_file())
    print(f"App folder: {app} ({size / 2**20:,.0f} MiB)", flush=True)
    if a.installer:
        iscc = a.iscc or shutil.which("iscc") or next(
            (str(p) for p in (Path(os.environ.get("ProgramFiles(x86)", "")) / "Inno Setup 6" / "ISCC.exe",
                              Path(os.environ.get("ProgramFiles", "")) / "Inno Setup 6" / "ISCC.exe",
                              Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe")
             if p.is_file()), None)
        if not iscc:
            sys.exit("ISCC.exe (Inno Setup 6) not found: install it from https://jrsoftware.org/isinfo.php")
        run([iscc, f"/DAppVersion={version()}", f"/DSourceDir={app}", f"/DOutputDir={a.out}", HERE / "installer.iss"])


if __name__ == "__main__":
    main()
