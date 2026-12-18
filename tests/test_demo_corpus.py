# SPDX-License-Identifier: GPL-3.0-or-later
"""The demo corpus of the Windows app (data/corpora/us-presidents-demo, made by
packaging/make_demo_corpus.py): the documented selection, and a consistent index. When the full
sample corpus it was cut from is present (it is not in the public repository), also check that the
committed demo is exactly what the script produces and that every document is copied unchanged."""
import collections
import filecmp
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "data" / "corpora" / "us-presidents-demo"
SRC = ROOT / "data" / "corpora" / "21st-century-presidents"
sys.path.insert(0, str(ROOT / "packaging"))
HAS_SRC = (SRC / "index" / "meta.json").exists()

import make_demo_corpus as demo  # noqa: E402


@pytest.fixture(scope="module")
def corpus():
    from app.corpus import Corpus
    return Corpus(DEMO)


def test_selection_rule(corpus):
    groups = collections.Counter((d["president"], d["year"]) for d in corpus.docs)
    assert corpus.n_docs == 83 and corpus.N == 222_252
    assert {p for p, _ in groups} == {"Bush", "Obama"}
    assert all(groups[("Bush", str(y))] == 5 for y in range(2001, 2009))
    assert all(groups[("Obama", str(y))] == 5 for y in range(2009, 2017))
    assert groups[("Obama", "2017")] == 3 and ("Obama", "2008") not in groups
    meta = corpus.meta
    assert meta["sample"]["source_docs"] == 3326 and "default_rng(2026)" in meta["sample"]["rule"]
    subs = json.loads((DEMO / "subcorpora.json").read_text(encoding="utf-8"))
    assert [s["name"] for s in subs] == ["president: Bush", "president: Obama"]


def test_index_is_consistent(corpus):
    c = corpus
    assert c.sent[0] == 0 and np.all(np.diff(c.sent) >= 0) and np.all(np.diff(c.sent) <= 1)
    starts = c.doc_starts[1:-1]
    assert np.all(c.sent[starts] != c.sent[starts - 1])                 # no sentence spans two documents
    assert c.meta["n_sentences"] == int(c.sent[-1]) + 1 == 11_551
    for attr in ("word", "lc", "lemma", "tag", "pos"):                  # no unused or missing lexicon entries
        assert len(np.unique(c._cols[attr])) == len(c._lex[attr])
    assert c.kwic(c.build_cql("terrorism", "simple", False), page_size=5)["total"] > 0


@pytest.mark.skipif(not HAS_SRC, reason="the full sample corpus is not in the repository")
def test_script_reproduces_the_committed_demo(tmp_path):
    out = tmp_path / "demo"
    demo.main([str(out), "--no-inverted-index"])
    for rel in ["schema.json", "subcorpora.json", *(f"index/{p.name}" for p in (DEMO / "index").iterdir()
                                                   if not p.name.endswith((".inv.npy", ".invoff.npy")))]:
        assert filecmp.cmp(out / rel, DEMO / rel, shallow=False), rel


@pytest.mark.skipif(not HAS_SRC, reason="the full sample corpus is not in the repository")
def test_documents_copied_unchanged(corpus):
    from app.corpus import Corpus
    src, out = Corpus(SRC), corpus
    keep = demo.select(src.docs)
    assert keep == demo.select(src.docs) and keep == sorted(set(keep))
    assert out.docs == [src.docs[i] for i in keep]
    for k, d in enumerate(keep):
        a, b = int(src.doc_starts[d]), int(src.doc_starts[d + 1])
        c, e = int(out.doc_starts[k]), int(out.doc_starts[k + 1])
        for attr in ("word", "lc", "lemma", "tag", "pos"):
            assert [src._lex[attr][i] for i in src._cols[attr][a:b]] == [out._lex[attr][i] for i in out._cols[attr][c:e]]
        assert np.array_equal(src.ws[a:b], out.ws[c:e])
        assert np.array_equal(np.flatnonzero(np.diff(src.sent[a:b])), np.flatnonzero(np.diff(out.sent[c:e])))
    assert demo.select(src.docs, per_year=2, seed=1) != demo.select(src.docs, per_year=2, seed=2)
