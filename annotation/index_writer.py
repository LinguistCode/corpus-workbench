# SPDX-License-Identifier: GPL-3.0-or-later
"""Collect tokens and write an index in the format read by app/corpus.py (format 1).

Same files as build_corpus.py: <attr>.npy (int32 ids) + <attr>.lex.json for word, lc, lemma,
tag, pos; ws.npy, sent.npy, doc_starts.npy, docs.json, meta.json.
"""
from __future__ import annotations

import json
import time
from array import array
from pathlib import Path

import numpy as np

ATTRS = ["word", "lc", "lemma", "tag", "pos"]
WS_NONE, WS_SPACE, WS_NEWLINE = 0, 1, 2


class IndexBuilder:
    def __init__(self):
        self.lex = {k: {} for k in ATTRS}
        self.cols = {k: array("i") for k in ATTRS}
        self.ws = array("B")
        self.sent = array("i")
        self.doc_starts = [0]
        self.docs_meta: list[dict] = []
        self.sent_id = -1

    def _id(self, attr, value):
        d = self.lex[attr]
        i = d.get(value)
        if i is None:
            i = d[value] = len(d)
        return i

    @property
    def n_tokens(self) -> int:
        return len(self.ws)

    def add_sentence(self, words, lemmas, tags, upos, spaces):
        """spaces[i]: WS_* after token i."""
        if not words:
            return
        self.sent_id += 1
        for w, l, t, p, s in zip(words, lemmas, tags, upos, spaces):
            self.cols["word"].append(self._id("word", w))
            self.cols["lc"].append(self._id("lc", w.lower()))
            self.cols["lemma"].append(self._id("lemma", l if l else w))
            self.cols["tag"].append(self._id("tag", t or "_"))
            self.cols["pos"].append(self._id("pos", p or "_"))
            self.ws.append(s)
            self.sent.append(self.sent_id)

    def end_doc(self, meta: dict):
        if len(self.ws) > self.doc_starts[-1]:
            self.ws[-1] = WS_NEWLINE
        self.doc_starts.append(len(self.ws))
        self.docs_meta.append(meta)

    def write(self, out: Path, meta: dict, inverted_index: bool = True):
        """Write the index files to `out` (the index/ folder), then, unless
        inverted_index is False, the inverted index (app/invindex.py)."""
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        for k in ATTRS:
            np.save(out / f"{k}.npy", np.frombuffer(self.cols[k], dtype=np.int32))
            inv = [None] * len(self.lex[k])
            for s, i in self.lex[k].items():
                inv[i] = s
            (out / f"{k}.lex.json").write_text(json.dumps(inv, ensure_ascii=False), encoding="utf-8")
        np.save(out / "ws.npy", np.frombuffer(self.ws, dtype=np.uint8))
        np.save(out / "sent.npy", np.frombuffer(self.sent, dtype=np.int32))
        np.save(out / "doc_starts.npy", np.asarray(self.doc_starts, dtype=np.int64))
        (out / "docs.json").write_text(json.dumps(self.docs_meta, ensure_ascii=False), encoding="utf-8")
        full = {
            "format": 1,
            "n_tokens": len(self.ws),
            "n_docs": len(self.docs_meta),
            "n_sentences": self.sent_id + 1,
            "attrs": ATTRS,
            "built": time.strftime("%Y-%m-%d %H:%M"),
            **meta,
        }
        (out / "meta.json").write_text(json.dumps(full, indent=2, ensure_ascii=False), encoding="utf-8")
        if inverted_index:
            from app.invindex import build as build_inverted_index
            build_inverted_index(out)
        return full
