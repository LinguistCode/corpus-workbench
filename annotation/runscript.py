# SPDX-License-Identifier: GPL-3.0-or-later
"""Run a Python script as `python script.py args`, with the script's folder first on sys.path.

    python -X utf8 annotation/runscript.py SCRIPT [ARGS...]

In isolated mode (-I, or an embeddable Python distribution with a ._pth file) the folder of a
script started as `python script.py` is not added to sys.path, so a script that imports a module
next to it (as unitok's tools may) fails. This wrapper gives the usual behaviour in every mode.
"""
import runpy
import sys
from pathlib import Path


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: python runscript.py SCRIPT [ARGS...]")
    script = Path(sys.argv[1]).resolve()
    sys.argv = [str(script)] + sys.argv[2:]
    sys.path.insert(0, str(script.parent))
    runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()
