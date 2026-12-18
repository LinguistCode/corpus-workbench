#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Export a corpus as a portable .zip archive, or import such an archive (app/archive.py).

The archive holds the index, the metadata schema, the subcorpora, the excluded documents and
the coding projects. On import every file is checked (paths, sizes, SHA-256, index format and
consistency) before the corpus is used, and the inverted index is computed again.

Examples:
  python corpus_archive.py export data/corpora/my-corpus my-corpus.zip
  python corpus_archive.py import my-corpus.zip --output data/corpora/my-copy/index --name "My copy"
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export", help="write the archive of a corpus")
    e.add_argument("corpus", type=Path, help="corpus folder (the one holding index/)")
    e.add_argument("archive", type=Path, help="the .zip file to write")
    i = sub.add_parser("import", help="check an archive and extract its corpus")
    i.add_argument("archive", type=Path)
    i.add_argument("--output", type=Path, required=True, help="the index folder to create")
    i.add_argument("--corpus-files", type=Path,
                   help="where the schema, subcorpora, excluded documents and coding projects go "
                        "(default: the parent of --output)")
    i.add_argument("--name", help="display name of the imported corpus (default: the archive's)")
    i.add_argument("--no-inverted-index", action="store_true", help="do not compute the inverted index")
    a = p.parse_args(argv)

    from app import archive
    log = lambda m: print(m, flush=True)  # noqa: E731
    if a.cmd == "export":
        tmp = a.archive.with_name(a.archive.name + ".part")
        with open(tmp, "wb") as fh:
            m = archive.write_archive(a.corpus, fh, log)
        tmp.replace(a.archive)
        print(f"Done: {a.archive} ({len(m['files'])} files, {a.archive.stat().st_size / 2**20:,.1f} MiB)")
        return
    try:
        meta = archive.import_archive(a.archive, a.output, a.corpus_files or a.output.parent, a.name, log)
    except archive.ArchiveError as ex:
        sys.exit(str(ex))
    if not a.no_inverted_index:
        from app.invindex import build
        log("Inverted index")
        build(a.output)
    print(f"Done: “{meta['name']}”, {meta['n_docs']:,} documents, {meta['n_tokens']:,} tokens -> {a.output}")


if __name__ == "__main__":
    main()
