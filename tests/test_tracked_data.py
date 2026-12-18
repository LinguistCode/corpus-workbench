# SPDX-License-Identifier: GPL-3.0-or-later
"""What the repository may contain under data/: only the small demo corpus, never a full corpus."""
import collections
import json
import shutil
import subprocess

import pytest

from conftest import ROOT

DEMO = ROOT / "data" / "corpora" / "us-presidents-demo"


def tracked(prefix):
    if shutil.which("git") is None or not (ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    out = subprocess.run(["git", "ls-files", "-z", "--", prefix], cwd=ROOT, capture_output=True, check=True)
    return [p for p in out.stdout.decode("utf-8").split("\0") if p]


def test_only_the_demo_corpus_is_tracked():
    corpora = {p.split("/")[2] for p in tracked("data/corpora")}
    assert corpora == {"us-presidents-demo"}


def test_tracked_data_is_small():
    size = sum((ROOT / p).stat().st_size for p in tracked("data"))
    assert size < 10 * 2**20, f"{size / 2**20:.1f} MiB tracked under data/"


def test_demo_corpus_composition():
    """5 speeches per president-year (Bush 2001-2008, Obama 2009-2016) + Obama's 3 of January 2017."""
    docs = json.loads((DEMO / "index" / "docs.json").read_text(encoding="utf-8"))
    per_year = collections.Counter((d["president"], int(d["year"])) for d in docs)
    expected = {("Bush", y): 5 for y in range(2001, 2009)} | {("Obama", y): 5 for y in range(2009, 2017)}
    expected[("Obama", 2017)] = 3
    assert per_year == expected
    meta = json.loads((DEMO / "index" / "meta.json").read_text(encoding="utf-8"))
    assert (meta["n_docs"], meta["n_tokens"]) == (83, 222_252)


def test_demo_corpus_loads_and_answers():
    from app.corpus import Corpus
    c = Corpus(DEMO)
    assert c.N == 222_252 and c.n_docs == len(c.docs) == 83
    assert c.default_group_attr() == "president" and c.time_attrs() == ["date", "year"]
    assert int(c.doc_len.sum()) == c.N and c.info()["sentences"] == 11_551
    hits = c.kwic('[lemma="freedom"]')
    assert hits["total"] > 0
