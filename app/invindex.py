# SPDX-License-Identifier: GPL-3.0-or-later
"""
Inverted index: for each attribute value (lexicon id), the sorted corpus positions
where it occurs.

Files, next to the columns in <corpus>/index/:

  <attr>.inv.npy      uint32, length N: corpus positions grouped by lexicon id
                      (id 0 first), ascending within each id
  <attr>.invoff.npy   int64, length n_types + 1: the positions of id i are
                      inv[off[i]:off[i+1]]

Only the offsets are kept in memory (8 bytes per type). Posting lists are read
from disk with ordinary file reads when a query needs them, so the process does
not hold the index (4 bytes per token and attribute) in RAM; repeated reads are
served by the operating system's page cache. The file is opened per read and not
memory-mapped: replacing an index while the app runs cannot crash it (no SIGBUS)
and does not hit Windows file locks. A file replaced or modified after start-up
(other size, modification time or inode) is ignored: the matcher falls back to
scanning the column until the corpus is reloaded. Query results are the same
with or without the index; only their speed differs.

Build it with build_corpus.py, or for an existing corpus:

  python -m app.invindex data/corpora/<id>            # all attributes
  python -m app.invindex data/corpora/<id> --attrs word,lc,lemma
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

INV_SUFFIX = ".inv.npy"
OFF_SUFFIX = ".invoff.npy"
MAX_N = np.iinfo(np.uint32).max   # positions are stored as uint32


def _index_dir(path: Path) -> Path:
    path = Path(path)
    return path if (path / "meta.json").exists() else path / "index"


def _atomic_save(path: Path, arr: np.ndarray):
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        np.save(f, arr)
    os.replace(tmp, path)     # readers holding the old file keep reading the old file


def build_attr(col: np.ndarray, n_types: int) -> tuple[np.ndarray, np.ndarray]:
    """Posting lists of one column: (positions grouped by id, offsets)."""
    if len(col) > MAX_N:
        raise ValueError(f"Corpus too large for uint32 positions ({len(col):,} tokens)")
    # a stable sort keeps positions ascending within each id
    inv = np.argsort(col, kind="stable").astype(np.uint32)
    off = np.zeros(n_types + 1, np.int64)
    np.cumsum(np.bincount(col, minlength=n_types), out=off[1:])
    return inv, off


def build(path: Path, attrs: list[str] | None = None, quiet: bool = False) -> list[str]:
    """Write the inverted index of the corpus index at `path` (the corpus folder or its
    index/ folder). Returns the attributes indexed."""
    idx = _index_dir(path)
    meta = json.loads((idx / "meta.json").read_text(encoding="utf-8"))
    attrs = list(attrs or meta["attrs"])
    for a in attrs:
        if a not in meta["attrs"]:
            raise ValueError(f"Unknown attribute {a!r}; available: {', '.join(meta['attrs'])}")
        col = np.load(idx / f"{a}.npy")
        n_types = len(json.loads((idx / f"{a}.lex.json").read_text(encoding="utf-8")))
        inv, off = build_attr(col, n_types)
        del col
        # offsets last: a reader that sees the new offsets also sees the new postings
        _atomic_save(idx / f"{a}{INV_SUFFIX}", inv)
        _atomic_save(idx / f"{a}{OFF_SUFFIX}", off)
        if not quiet:
            print(f"  inverted index {a}: {n_types:,} types, {inv.nbytes / 2**20:,.1f} MiB", flush=True)
    return attrs


class InvertedIndex:
    """Read access to the posting lists of one corpus; one instance per loaded corpus."""

    def __init__(self, index_dir: Path, n_tokens: int, lex_sizes: dict[str, int]):
        self.dir = Path(index_dir)
        self.N = n_tokens
        self._off: dict[str, np.ndarray] = {}
        self._data: dict[str, tuple[Path, int, tuple]] = {}   # attr -> (file, data offset, file identity)
        for a, n_types in lex_sizes.items():
            inv_p, off_p = self.dir / f"{a}{INV_SUFFIX}", self.dir / f"{a}{OFF_SUFFIX}"
            if not (inv_p.exists() and off_p.exists()):
                continue
            try:
                off = np.load(off_p)
                with open(inv_p, "rb") as f:
                    start, size = self._header(f)
                    ident = self._identity(f)
                if (len(off) != n_types + 1 or off[0] != 0 or off[-1] != n_tokens
                        or size != start + 4 * n_tokens):
                    log.warning("Inverted index for %s in %s does not match the corpus; ignored "
                                "(rebuild it with python -m app.invindex)", a, self.dir)
                    continue
            except (OSError, ValueError) as ex:
                log.warning("Cannot read the inverted index for %s in %s: %s", a, self.dir, ex)
                continue
            self._off[a] = off
            self._data[a] = (inv_p, start, ident)

    @staticmethod
    def _header(f) -> tuple[int, int]:
        version = np.lib.format.read_magic(f)
        if version == (1, 0):
            shape, fortran, dtype = np.lib.format.read_array_header_1_0(f)
        else:
            shape, fortran, dtype = np.lib.format.read_array_header_2_0(f)
        if dtype != np.dtype(np.uint32) or fortran or len(shape) != 1:
            raise ValueError("unexpected array format")
        return f.tell(), os.fstat(f.fileno()).st_size

    @staticmethod
    def _identity(f) -> tuple:
        st = os.fstat(f.fileno())
        return st.st_size, st.st_mtime_ns, st.st_ino

    @property
    def attrs(self) -> list[str]:
        return list(self._off)

    def has(self, attr: str) -> bool:
        return attr in self._off

    def counts(self, attr: str) -> np.ndarray:
        return np.diff(self._off[attr])

    def positions(self, attr: str, ids: np.ndarray) -> np.ndarray | None:
        """Sorted int64 positions of the given lexicon ids (each id at most once), or None
        if the index file changed on disk since it was loaded."""
        off = self._off[attr]
        ids = np.asarray(ids, np.int64)
        if not len(ids):
            return np.zeros(0, np.int64)
        ids = np.sort(ids)
        # merge runs of consecutive ids into one read each
        brk = np.flatnonzero(np.diff(ids) != 1) + 1
        firsts = ids[np.r_[0, brk]]
        lasts = ids[np.r_[brk - 1, len(ids) - 1]]
        lo, hi = off[firsts], off[lasts + 1]
        total = int((hi - lo).sum())
        out = np.empty(total, np.uint32)
        path, start, ident = self._data[attr]
        try:
            with open(path, "rb") as f:
                if self._identity(f) != ident:
                    raise OSError("file replaced")
                k = 0
                for a, b in zip(lo.tolist(), hi.tolist()):
                    if b == a:
                        continue
                    f.seek(start + 4 * a)
                    n = f.readinto(memoryview(out[k:k + b - a]).cast("B"))
                    if n != 4 * (b - a):
                        raise OSError("short read")
                    k += b - a
        except OSError as ex:
            log.warning("Inverted index %s changed on disk or is unreadable (%s); "
                        "falling back to column scans until the corpus is reloaded", path, ex)
            self._off.pop(attr, None)
            self._data.pop(attr, None)
            return None
        if len(ids) > 1:
            out.sort()      # positions are ascending within an id, not across ids
        pos = out.astype(np.int64)
        return pos


def main(argv=None):
    p = argparse.ArgumentParser(description="Build the inverted index of an existing corpus.")
    p.add_argument("corpus", type=Path, help="corpus folder (data/corpora/<id>) or its index/ folder")
    p.add_argument("--attrs", help="comma-separated attributes (default: all)")
    a = p.parse_args(argv)
    if not (_index_dir(a.corpus) / "meta.json").exists():
        sys.exit(f"No corpus index in {a.corpus}")
    build(a.corpus, a.attrs.split(",") if a.attrs else None)


if __name__ == "__main__":
    main()
