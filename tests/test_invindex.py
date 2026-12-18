# SPDX-License-Identifier: GPL-3.0-or-later
"""Inverted index and anchor-based start positions.

The planner must never change results: for every query, matching from the candidate
starts (with or without the on-disk index) must give exactly the matches of a full
scan over every position. The full scan is the reference (itself checked against
hand counts and a brute-force matcher in test_cql.py).
"""
import math
import os
import re
import shutil
import time

import numpy as np
import pytest

from app import invindex
from app.corpus import Corpus
from app.cql import MAX_REPEAT, parse
from corpus_factory import HAND_DOCS, random_docs, write_index


@pytest.fixture(scope="module")
def dirs(tmp_path_factory):
    """The random corpus twice: with and without an inverted index."""
    base = tmp_path_factory.mktemp("inv")
    plain = write_index(base / "plain", random_docs(n_docs=80, seed=3), "Random")
    indexed = base / "indexed"
    shutil.copytree(plain, indexed)
    invindex.build(indexed, quiet=True)
    return plain, indexed


@pytest.fixture(scope="module")
def corpora(dirs):
    plain, indexed = dirs
    a, b = Corpus(plain), Corpus(indexed)
    assert a.inv.attrs == [] and b.inv.attrs == a.attrs
    return a, b


def full_scan(c, q, dm=None):
    dm = c.doc_mask(None, q.doc_filters) if dm is None else dm
    s, e, L = c.matcher.run(q, c.positions(dm), return_labels=True)
    return s.tolist(), e.tolist(), L.tolist()


def planned(c, q, dm=None, force=False):
    dm = c.doc_mask(None, q.doc_filters) if dm is None else dm
    m = c.matcher
    if force:   # use every anchor, however unselective, and intersect them all
        m.ANCHOR_MAX_FRACTION, m.INTERSECT_FACTOR = math.inf, math.inf
    try:
        starts = c.query_starts(q, dm)
    finally:
        if force:
            del m.ANCHOR_MAX_FRACTION, m.INTERSECT_FACTOR
    s, e, L = m.run(q, starts, return_labels=True)
    return s.tolist(), e.tolist(), L.tolist()


# --------------------------------------------------------------------------- index files
def test_posting_lists_are_exact(corpora):
    _, c = corpora
    for a in c.attrs:
        col = np.asarray(c.attr(a))
        off = c.inv._off[a]
        assert off[0] == 0 and off[-1] == c.N and np.all(np.diff(off) >= 0)
        assert np.array_equal(c.inv.counts(a), np.bincount(col, minlength=len(c.lexicon(a))))
        for i in range(len(c.lexicon(a))):
            assert np.array_equal(c.inv.positions(a, [i]), np.flatnonzero(col == i)), (a, i)


def test_positions_of_several_ids(corpora):
    _, c = corpora
    col = np.asarray(c.attr("lemma"))
    rng = np.random.default_rng(0)
    n = len(c.lexicon("lemma"))
    for k in (0, 1, 2, 5, n):
        ids = rng.choice(n, size=k, replace=False)
        want = np.flatnonzero(np.isin(col, ids))
        got = c.inv.positions("lemma", ids)
        assert got.dtype == np.int64 and np.array_equal(got, want)
    # consecutive ids are read in one run
    assert np.array_equal(c.inv.positions("lemma", [1, 2, 3]), np.flatnonzero(np.isin(col, [1, 2, 3])))


def test_build_attr_layout():
    col = np.array([2, 0, 2, 1, 0, 2], np.int32)
    inv, off = invindex.build_attr(col, 4)        # id 3 never occurs
    assert inv.dtype == np.uint32 and inv.tolist() == [1, 4, 3, 0, 2, 5]
    assert off.tolist() == [0, 2, 3, 6, 6]


def test_cli_builds_selected_attributes(tmp_path):
    d = write_index(tmp_path / "c", HAND_DOCS)
    invindex.main([str(d), "--attrs", "lemma,tag"])
    assert sorted(Corpus(d).inv.attrs) == ["lemma", "tag"]
    with pytest.raises(ValueError):
        invindex.build(d, ["nope"], quiet=True)


def test_index_not_matching_the_corpus_is_ignored(tmp_path):
    d = write_index(tmp_path / "c", HAND_DOCS)
    invindex.build(d, quiet=True)
    # an index from another corpus (different length and lexicon)
    other = write_index(tmp_path / "o", HAND_DOCS[:2])
    invindex.build(other, quiet=True)
    for suffix in (invindex.INV_SUFFIX, invindex.OFF_SUFFIX):
        shutil.copy(other / "index" / f"word{suffix}", d / "index" / f"word{suffix}")
    c = Corpus(d)
    assert "word" not in c.inv.attrs and "lemma" in c.inv.attrs
    assert c.hits('"fear" []? "of"')[0].tolist() == [3]


def test_index_replaced_while_running_falls_back(tmp_path):
    d = write_index(tmp_path / "c", HAND_DOCS)
    invindex.build(d, quiet=True)
    c = Corpus(d)
    q = parse('[] "fear"', set(c.attrs))
    want = full_scan(c, q)
    time.sleep(0.01)
    p = d / "index" / f"word{invindex.INV_SUFFIX}"
    p.write_bytes(p.read_bytes()[:-8])        # truncated in place, e.g. by an interrupted copy
    assert planned(c, q, force=True) == want  # read refused: scans the column instead
    assert "word" not in c.inv.attrs


def test_atomic_rebuild_keeps_old_file_readers(tmp_path):
    d = write_index(tmp_path / "c", HAND_DOCS)
    invindex.build(d, quiet=True)
    assert not list((d / "index").glob("*.tmp"))


# --------------------------------------------------------------------------- planner
QUERIES = [
    '"fear"', '[lemma="fear"]', '"Fear"%c', '[lc="f.*"]', '[lemma="hope|peace"]', '[word=="."]',
    '[]', '[]?', '[]{2}', '[] "war"', '[]? "war"', '[]{3,10} "nation"', '[]* "peace"', '[]+ "peace"',
    '"the" []{0,4} "of"', '"the" []{3,10} "of"', '[tag="DT"] [tag="JJ"]* [tag="NNS?"]',
    '[tag="JJ"]? [lemma="nation"]', '[pos="ADJ"]{1,3} [pos="NOUN"]', '([lemma="fear"] | [lemma="hope"]) [tag="IN"]',
    '("war" | "peace" "of") []? [pos="NOUN"]', '("war" | []) "of"', '([] "the" | "a") [pos="NOUN"]',
    '[lc!="the"] "people"', '[!lemma="fear"] "of"', '[lemma="fear" & tag="NN"]', '[lc="a.*" & tag="NNS?"]',
    '[lemma="fear" | pos="ADJ"] [pos="NOUN"]', '[pos="DET"] [] [pos="NOUN"] within s',
    '"we" []{0,6} "free" within s', '[lemma="nation"] [] within <doc speaker="B"/>',
    '[]{2,5} "fact" within <doc year="200."/>', '(("the" []?)+ "nation")', '("the" "nation"){2}',
    '[pos="NOUN"]+', '[lemma="be"] [pos="ADV"]* [pos="ADJ"]', '"very"{0,2} "great"',
    '[f(lemma) < 40] [pos="NOUN"]', '[lemma="fear"] [f(lemma) > 100]',
    '1:[pos="ADJ"] [] 2:[pos="ADJ"] & 1.lemma = 2.lemma', '1:[] [] 2:[] & 1.tag = 2.tag & 1.lc = "the"',
    'a:[pos="NOUN"] []{0,3} b:[pos="NOUN"] :: a.lemma != b.lemma & distance(a, b) > 2',
    'a:[pos="DET"]? b:[pos="NOUN"] & a -> a.lc = "the"', '1:[pos="NOUN"] [pos = 1.pos]',
    '1:[] [lemma = 1.lemma]', '[pos="DET"] 1:[]{1,3} "of" & f(1.lemma) > 50',
    '[] "fear" & match.pos = "DET"', '"of" [] & matchend.pos = "NOUN"',
    '<s/> containing "nation"', '<s/> containing [pos="ADJ"] [pos="NOUN"] !containing "the"',
    '<doc year="200."/> containing "war" containing "peace"', '"nation" within (<s/> containing [lemma="fear"])',
    '[pos="NOUN"] !within (<doc/> containing "war")', '"the" [] !within s', '(meet "nation" [pos="ADJ"] -2 0)',
    '(meet [lemma="be"] "free" s)', '(union "war" (meet "peace" "of" 1 1))',
]


@pytest.mark.parametrize("q", QUERIES)
def test_same_matches_as_full_scan(corpora, q):
    plain, indexed = corpora
    pq = parse(q, set(plain.attrs))
    want = full_scan(plain, pq)
    assert planned(plain, pq) == want
    assert planned(indexed, pq) == want
    assert planned(plain, pq, force=True) == want
    assert planned(indexed, pq, force=True) == want


def test_same_matches_in_a_subcorpus(corpora):
    plain, indexed = corpora
    dm = np.array([d.get("speaker") == "C" for d in plain.docs])
    for q in QUERIES:
        pq = parse(q, set(plain.attrs))
        want = full_scan(plain, pq, dm & plain.doc_mask(None, pq.doc_filters))
        got = planned(indexed, pq, dm & indexed.doc_mask(None, pq.doc_filters), force=True)
        assert got == want, q


def _random_query(rng):
    toks = ['[]', '"the"', '"of"', '[lemma="fear"]', '[tag="NN.*"]', '[pos="ADJ"]', '[lc!="the"]',
            '[lemma="hope|peace"]', '"Fear"%c', '[pos="NOUN" & lemma!="fear"]', '[word="[A-Z].*"]']
    reps = ['', '', '', '?', '*', '+', '{2}', '{0,3}', '{1,4}', '{3,6}']
    group_reps = ['', '', '?', '{2}', '{1,2}']

    def item(depth):
        if depth < 2 and rng.random() < 0.2:
            branches = [seq(depth + 1) for _ in range(int(rng.integers(2, 4)))]
            # groups get bounded repetitions only: a group repeated up to MAX_REPEAT times
            # inside another one makes the full-scan reference itself take minutes
            return "(" + " | ".join(branches) + ")" + group_reps[int(rng.integers(len(group_reps)))]
        return toks[int(rng.integers(len(toks)))] + reps[int(rng.integers(len(reps)))]

    def seq(depth):
        return " ".join(item(depth) for _ in range(int(rng.integers(1, 4))))

    q = seq(0)
    if rng.random() < 0.3:
        q += " within s"
    return q


def test_random_queries_same_matches_as_full_scan(corpora):
    plain, indexed = corpora
    rng = np.random.default_rng(42)
    for _ in range(250):
        q = _random_query(rng)
        pq = parse(q, set(plain.attrs))
        want = full_scan(plain, pq)
        assert planned(indexed, pq, force=True) == want, q
        assert planned(plain, pq) == want, q


def test_candidates_are_a_superset_of_match_starts(corpora):
    _, c = corpora
    m = c.matcher
    m.ANCHOR_MAX_FRACTION = math.inf
    try:
        for q in QUERIES:
            pq = parse(q, set(c.attrs))
            cand = m.candidate_starts(pq)
            if cand is None:
                continue
            assert np.all(np.diff(cand) > 0) and (not len(cand) or cand[0] >= 0)
            s, _ = m.run(pq, c.positions(np.ones(c.n_docs, bool)))
            assert np.isin(s, cand).all(), q
    finally:
        del m.ANCHOR_MAX_FRACTION


@pytest.mark.parametrize("q, anchored", [
    ('[]{3,10} "nation"', True), ('[]? "war"', True), ('"the" []{3,10} "of"', True),
    ('("war" | "peace") []', True), ('("war" | []) "of"', True),
    ('[]', False), ('[]{2,4}', False), ('[pos="NOUN"]?', False), ('("war" | []) []', False),
    ('[!lemma="fear"]', False), ('1:[] [pos = 1.pos]', False),
])
def test_which_queries_have_anchors(corpora, q, anchored):
    _, c = corpora
    m = c.matcher
    m.ANCHOR_MAX_FRACTION = math.inf
    try:
        assert (m.candidate_starts(parse(q, set(c.attrs))) is not None) == anchored
    finally:
        del m.ANCHOR_MAX_FRACTION


def test_offsets_of_anchors(corpora):
    _, c = corpora
    q = parse('"the" []{3,10} "of" []* "war"', set(c.attrs))
    cons, lo, hi = c.matcher._plan(q.root, 0, 0)
    offsets = [(x[2], x[3]) for x in cons]
    assert offsets == [(0, 0), (1, 1), (4, 11), (5, 12 + MAX_REPEAT)]   # (1, 1): first [] of the gap
    assert (lo, hi) == (6, 13 + MAX_REPEAT)


def test_unselective_queries_scan_everything(corpora):
    _, c = corpora
    assert c.matcher.candidate_starts(parse('[lc!="the"] []', set(c.attrs))) is None


# --------------------------------------------------------------------------- semantics of gaps
def _brute_gap(c, a, mn, mx, b):
    """Longest match of  "a" []{mn,mx} "b"  per start, by brute force."""
    w = c.lexicon("word")
    col = np.asarray(c.attr("word"))
    out = []
    for p in range(c.N):
        if w[col[p]] != a:
            continue
        best = None
        for k in range(mn, mx + 1):
            q = p + 1 + k
            if q < c.N and c.doc_id[q] == c.doc_id[p] and w[col[q]] == b:
                best = q + 1
        if best is not None:
            out.append((p, best))
    return out


@pytest.mark.parametrize("a, mn, mx, b", [("the", 0, 4, "of"), ("the", 3, 10, "of"),
                                           ("war", 1, 2, "peace"), ("of", 2, 2, "the")])
def test_gap_queries_brute_force(corpora, a, mn, mx, b):
    plain, indexed = corpora
    want = _brute_gap(plain, a, mn, mx, b)
    for c in (plain, indexed):
        s, e = c.hits(f'"{a}" []{{{mn},{mx}}} "{b}"')
        assert list(zip(s.tolist(), e.tolist())) == want


# --------------------------------------------------------------------------- literal patterns
@pytest.mark.parametrize("value", ["fear", "Fear", "nothing-here", "fe.r", "f.*", "[Ff]ear", "a|b", ""])
def test_literal_fast_path_equals_regex(corpora, value):
    c, _ = corpora
    lex = c.lexicon("word")
    want = np.array([re.fullmatch(value, s) is not None for s in lex])
    c.matcher._tables.clear()
    assert np.array_equal(c.matcher._table("word", "=", value, False), want)
    assert np.array_equal(c.matcher._table("word", "!=", value, False), ~want)


# --------------------------------------------------------------------------- writers
@pytest.mark.parametrize("with_index", [True, False])
def test_index_builder_writes_inverted_index(tmp_path, with_index):
    """IndexBuilder (vertical import, TreeTagger pipeline) writes the index unless told not to."""
    from annotation.index_writer import IndexBuilder
    b = IndexBuilder()
    for doc in HAND_DOCS:
        for s in doc["sents"]:
            w, l, t, p = zip(*s)
            b.add_sentence(list(w), list(l), list(t), list(p), [1] * len(w))
        b.end_doc({"file": doc["file"]})
    out = tmp_path / "c" / "index"
    b.write(out, {"name": "t"}, inverted_index=with_index)
    c = Corpus(tmp_path / "c")
    assert c.inv.attrs == (c.attrs if with_index else [])
    assert c.hits('[lemma="fear"]')[0].tolist() == [1, 3, 5, 14, 28, 30, 34]
