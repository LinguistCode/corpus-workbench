# SPDX-License-Identifier: GPL-3.0-or-later
"""Subcorpora: definitions by text types (values, number ranges, date ranges) or by lists of
documents, their sizes, persistence and caches, and the identity of every analysis on two
subcorpora that select the same documents in different ways."""
import datetime as dt
import json
import shutil

import numpy as np
import pytest

from app import subcorpora as sm
from app.corpus import Corpus
from corpus_factory import HAND_DOCS, T, random_docs, write_index


@pytest.fixture()
def hand(tmp_path):
    """A private copy of the hand corpus (subcorpora are saved on disk)."""
    return Corpus(write_index(tmp_path / "hand", HAND_DOCS, "Hand corpus"))


@pytest.fixture()
def rand(tmp_path):
    return Corpus(write_index(tmp_path / "rand", random_docs(), "Random corpus"))


def o(y, m, d):
    return dt.date(y, m, d).toordinal()


# ---------------------------------------------------------------- dates
def test_date_periods():
    assert sm.date_period("2001") == (o(2001, 1, 1), o(2001, 12, 31))
    assert sm.date_period("2000-02") == (o(2000, 2, 1), o(2000, 2, 29))      # leap year
    assert sm.date_period("1900-02") == (o(1900, 2, 1), o(1900, 2, 28))      # not a leap year
    assert sm.date_period("2001-12") == (o(2001, 12, 1), o(2001, 12, 31))
    assert sm.date_period("9999-12") == (o(9999, 12, 1), o(9999, 12, 31))
    assert sm.date_period("2001-03-29") == (o(2001, 3, 29), o(2001, 3, 29))
    for bad in ("2001-13", "2001-02-30", "01", "2001/02", "", None, "0000"):
        assert sm.date_period(bad) is None


def test_date_ranges_contain_the_whole_period():
    docs = [{"file": f, "d": d} for f, d in [("a", "2001"), ("b", "2001-06"), ("c", "2001-06-30"),
                                              ("d", "2002-01-01"), ("e", ""), ("f", "n.d."), ("g", "2000-12-31")]]
    sel = lambda lo, hi: [d["file"] for d, m in zip(docs, sm.rule_mask(docs, {"dates": {"d": [lo, hi]}})) if m]
    assert sel("2001", "2001") == ["a", "b", "c"]
    assert sel("2001-06", "2001-06") == ["b", "c"]          # the year 2001 is not inside June 2001
    assert sel("2001-06-30", None) == ["c", "d"]           # June 2001 starts before the 30th
    assert sel(None, "2001-06") == ["b", "c", "g"]          # the year 2001 ends after June
    assert sel("2000", "2002") == ["a", "b", "c", "d", "g"]  # no or invalid dates are never inside


def test_values_ranges_and_no_value():
    docs = [{"file": "a", "g": "x", "n": "3"}, {"file": "b", "g": "y", "n": "10"}, {"file": "c", "n": "x"},
            {"file": "d", "g": "", "n": "-1.5"}]
    pick = lambda e: [d["file"] for d, m in zip(docs, sm.rule_mask(docs, e)) if m]
    assert pick({"filters": {"g": ["x", "y"]}}) == ["a", "b"]
    assert pick({"filters": {"g": [""]}}) == ["c", "d"]       # (no value): missing or empty
    assert pick({"ranges": {"n": [3, 10]}}) == ["a", "b"]     # both ends included
    assert pick({"ranges": {"n": [None, 3]}}) == ["a", "d"]   # not a number: never in a range
    assert pick({"filters": {"g": ["x", "y"]}, "ranges": {"n": [4, None]}}) == ["b"]   # and between attributes


# ---------------------------------------------------------------- validation
ATTRS = {"g": {"label": "Genre"}, "n": {"label": "Pages"}, "d": {"label": "Date"}}
KEYS = ["a", "b", "c"]


@pytest.mark.parametrize("defn, msg", [
    ({"filters": {"zz": ["a"]}}, "Unknown document attribute"),
    ({"ranges": {"n": [5, 2]}}, "after"),
    ({"ranges": {"n": ["x", 2]}}, "numbers"),
    ({"dates": {"d": ["2001-13", None]}}, "not a date"),
    ({"dates": {"d": ["2002", "2001-06"]}}, "after"),
    ({"dates": {"d": [2001.5, None]}}, "Invalid date"),
    ({"documents": [0, 7]}, "Unknown document number"),
    ({"documents": [True]}, "Unknown document number"),
    ({"documents": []}, "Tick at least one"),
    ({"documents": [0], "filters": {"g": ["x"]}}, "not both"),
    ({}, "at least one value"),
    ({"filters": {"g": []}, "ranges": {"n": [None, None]}}, "at least one value"),
])
def test_invalid_definitions(defn, msg):
    with pytest.raises(ValueError, match=msg):
        sm.normalise(defn, ATTRS, KEYS)


def test_normalised_definitions():
    assert sm.normalise({"dates": {"d": [2001, "2004-12"]}}, ATTRS, KEYS) == \
        {"kind": "text_types", "filters": {}, "ranges": {}, "dates": {"d": ["2001", "2004-12"]}}
    assert sm.normalise({"dates": {"d": ["2001-06", "2001-06"]}}, ATTRS, KEYS)["dates"] == {"d": ["2001-06", "2001-06"]}
    assert sm.normalise({"filters": {"g": ["x", "x", None]}}, ATTRS, KEYS)["filters"] == {"g": ["x", ""]}
    assert sm.normalise({"documents": [2, 0, 2]}, ATTRS, KEYS) == {"kind": "documents", "docs": ["a", "c"]}
    assert sm.normalise({"docs": ["c", "c", {"file": "a", "n": 2}]}, ATTRS, KEYS)["docs"] == ["c", {"file": "a", "n": 2}]
    assert sm.clean_name("  Bush   first\tterm ") == "Bush first term"
    for bad in ("", "   ", "x" * 121):
        with pytest.raises(ValueError):
            sm.clean_name(bad)


def test_document_keys_with_shared_file_names():
    docs = [{"file": "w.vert#1"}, {"file": "ch"}, {"file": "ch"}, {"file": "x"}, {"file": "ch"}]
    keys = sm.doc_keys(docs)
    assert keys == ["w.vert#1", {"file": "ch", "n": 1}, {"file": "ch", "n": 2}, "x", {"file": "ch", "n": 3}]
    m, missing = sm.list_mask(keys, {"docs": [{"file": "ch", "n": 2}, "x", "gone", {"file": "ch", "n": 9}]})
    assert m.tolist() == [False, False, True, True, False] and missing == 2


# ---------------------------------------------------------------- corpus: sizes and counts by hand
def test_sizes_and_frequencies_by_hand(hand):
    # speaker B = documents 2 and 3: 4 + 6 and 5 + 3 tokens; lemma "fear" 1 + 2 times
    a = hand.save_subcorpus("B by type", {"speaker": ["B"]}, {})["id"]
    b = hand.save_subcorpus("B by list", documents=[2, 1])["id"]
    c = hand.save_subcorpus("B by date", dates={"year": ["2002", "2010-06"]})["id"]
    for sid in (a, b, c):
        p = hand.preview_subcorpus(sid=sid, with_ids=True)
        assert (p["docs"], p["tokens"], p["doc_ids"]) == (2, 18, [1, 2])
        k = hand.kwic('[lemma="fear"]', sid)
        assert k["total"] == 3 and k["size"] == 18 and k["pm"] == pytest.approx(3 / 18 * 1e6)
    listed = {s["name"]: s for s in hand.list_subcorpora()}
    assert listed["B by list"]["kind"] == "documents" and listed["B by list"]["docs"] == 2
    assert listed["B by list"]["description"] == "2 documents chosen one by one"
    assert listed["B by date"]["description"] == "year from 2002 to 2010-06"
    assert listed["B by type"]["description"] == "speaker ∈ {B}"
    assert hand.preview_subcorpus({"filters": {"speaker": ["A", "C"]}})["corpus"] == {"docs": 4, "tokens": len(hand.ws)}


def _same(x, y, alias, drop=("ms",)):
    """Results equal up to timing and the subcorpus's name (alias: name in y -> name in x)."""
    if isinstance(x, dict):
        assert set(x) == set(y)
        for k in x:
            if k not in drop:
                _same(x[k], y[k], alias, drop)
    elif isinstance(x, list):
        assert len(x) == len(y)
        for u, v in zip(x, y):
            _same(u, v, alias, drop)
    elif isinstance(x, float) and np.isnan(x):
        assert np.isnan(y)
    elif isinstance(y, str):
        assert x == alias.get(y, y)
    else:
        assert x == y


def test_every_analysis_identical_for_the_same_documents(rand):
    """A list of documents and a text-type rule that select the same documents give identical
    results in every analysis (the subcorpus enters only through its documents)."""
    rule = rand.save_subcorpus("speakers A and B", {"speaker": ["A", "B"]}, {})["id"]
    ids = rand.preview_subcorpus(sid=rule, with_ids=True)["doc_ids"]
    lst = rand.save_subcorpus("same, ticked", documents=ids)["id"]
    other = rand.save_subcorpus("speaker C", {"speaker": ["C"]}, {})["id"]
    q = '[lemma="fear"]'
    for f in (lambda s: rand.kwic(q, s, page_size=500),
              lambda s: rand.frequency(q, s, attr="year"),
              lambda s: rand.frequency(q, s, by="doc"),
              lambda s: rand.collocations(q, s, min_fab=1, min_fb=1),
              lambda s: rand.collocations(q, s, min_fab=1, min_fb=1, expected="span"),
              lambda s: rand.keywords(focus=s, ref_type="rest", min_freq=1),
              lambda s: rand.keywords(focus=s, ref_type="subcorpus", ref_id=other, min_freq=1),
              lambda s: rand.compare(q, s, group_attr="speaker", n_boot=50),
              lambda s: rand.lexical_diversity(s, window=20),
              lambda s: rand.over_time(q, s, time_attr="year", n_boot=50),
              lambda s: rand.compare(q, None, group_subcorpora=[s, other], n_boot=50)):
        _same(f(rule), f(lst), {"same, ticked": "speakers A and B"})


def test_exclusions_apply_to_every_subcorpus(hand):
    sid = hand.save_subcorpus("B", documents=[1, 2])["id"]
    hand.set_exclusions(add={"b/2005_two.txt": "test"})
    try:
        sc = next(s for s in hand.list_subcorpora() if s["id"] == sid)
        assert (sc["docs"], sc["tokens"], sc["excluded_docs"]) == (1, 8, 1)
        assert hand.kwic('[lemma="fear"]', sid)["total"] == 2
        with pytest.raises(ValueError, match="all excluded"):
            hand.save_subcorpus("only excluded", documents=[1])
        assert hand.preview_subcorpus({"documents": [1]}, with_ids=True)["doc_ids"] == []
    finally:
        hand.set_exclusions(clear=True)
    assert hand.kwic('[lemma="fear"]', sid)["total"] == 3


def test_names_order_rename_and_caches(hand):
    a = hand.save_subcorpus("First", {"speaker": ["A"]}, {})["id"]
    b = hand.save_subcorpus("Second", {"speaker": ["B"]}, {})["id"]
    with pytest.raises(ValueError, match="already exists"):
        hand.save_subcorpus(" first ", {"speaker": ["C"]}, {})
    with pytest.raises(ValueError, match="already exists"):
        hand.rename_subcorpus(b, "FIRST")
    with pytest.raises(ValueError, match="Unknown subcorpus"):
        hand.save_subcorpus("Third", {"speaker": ["C"]}, {}, sid="nope")
    with pytest.raises(ValueError, match="no document"):
        hand.save_subcorpus("Nobody", {"speaker": ["Z"]}, {})
    assert hand.kwic('[lemma="fear"]', a)["total"] == 3      # cached for subcorpus a
    hand.save_subcorpus("First", {"speaker": ["C"]}, {}, sid=a)  # same id, new definition
    assert hand.kwic('[lemma="fear"]', a)["total"] == 1       # the cache was dropped
    hand.rename_subcorpus(a, "Renamed")
    assert [s["name"] for s in hand.subcorpora] == ["Renamed", "Second"]   # editing keeps the order
    hand.delete_subcorpus(b)
    with pytest.raises(ValueError, match="Unknown subcorpus"):
        hand.kwic('"fear"', b)


def test_saved_on_disk_old_format_and_rebuilds(tmp_path):
    d = write_index(tmp_path / "c", HAND_DOCS, "Hand")
    # a file written by earlier versions: filters and ranges, no kind
    (d / "subcorpora.json").write_text(json.dumps([
        {"id": "old1", "name": "old rule", "filters": {"speaker": ["B"]}, "ranges": {"year": [2000, 2006]}}]), encoding="utf-8")
    c = Corpus(d)
    assert c.preview_subcorpus(sid="old1", with_ids=True)["doc_ids"] == [1]
    lst = c.save_subcorpus("ticked", documents=[0, 3])["id"]
    saved = json.loads((d / "subcorpora.json").read_text(encoding="utf-8"))
    assert saved[1] == {"id": lst, "name": "ticked", "kind": "documents", "docs": ["a/2001_one.txt", "c/2013_four.txt"]}
    # rebuilt without one of the listed documents, and with a new one: a list is fixed
    shutil.rmtree(d / "index")
    new_docs = [x for x in HAND_DOCS if x["file"] != "c/2013_four.txt"] + \
        [{"file": "d/2020_five.txt", "meta": {"speaker": "B", "year": 2004}, "sents": [T("fear/fear/NN/NOUN")]}]
    write_index(d, new_docs, "Hand")
    c2 = Corpus(d)
    sc = {s["name"]: s for s in c2.list_subcorpora()}
    assert (sc["ticked"]["docs"], sc["ticked"]["missing_docs"]) == (1, 1)
    assert "1 no longer" not in sc["ticked"]["description"]
    # ... while a rule follows the corpus: the new document joins it
    assert c2.preview_subcorpus(sid="old1", with_ids=True)["doc_ids"] == [1, 3]


def test_cross_corpus_reference_follows_the_other_subcorpus(tmp_path):
    a = Corpus(write_index(tmp_path / "a", HAND_DOCS, "A"), cid="a")
    b = Corpus(write_index(tmp_path / "b", HAND_DOCS, "B"), cid="b")
    sid = b.save_subcorpus("B", {"speaker": ["B"]}, {})["id"]
    f1, n1 = a.freqs_in(b, sid, "lc", "tokens")
    b.save_subcorpus("B", {"speaker": ["A"]}, {}, sid=sid)
    f2, n2 = a.freqs_in(b, sid, "lc", "tokens")
    assert n1 == 18 and n2 == 13 and not np.array_equal(f1, f2)


def test_documents_values_and_concordance_documents(hand):
    t = hand.documents_table()
    assert [(d["i"], d["meta"]["file"], d["tokens"]) for d in t] == \
        [(0, "a/2001_one.txt", 13), (1, "b/2005_two.txt", 10), (2, "b/2009_three.txt", 8), (3, "c/2013_four.txt", 10)]
    v = hand.attr_values("speaker")
    assert v["values"] == [{"value": "B", "docs": 2, "tokens": 18}, {"value": "A", "docs": 1, "tokens": 13},
                           {"value": "C", "docs": 1, "tokens": 10}]
    assert [x["value"] for x in hand.attr_values("speaker", q="b")["values"]] == ["B"]
    with pytest.raises(ValueError):
        hand.attr_values("nope")
    # "fear" (lemma): documents 0 (3 lines), 1 (1), 2 (2), 3 (1)
    q = '[lemma="fear"]'
    assert hand.hit_documents(q)["doc_ids"] == [0, 1, 2, 3]
    flt = {"mode": "pos", "attr": "lemma", "value": "of", "left": 1, "right": 1}
    r = hand.hit_documents(q, flt=flt)          # "fear of" and "of fear": document 0 only
    assert r["doc_ids"] == [0] and r["lines"] == 2
    sid = hand.save_subcorpus("B", {"speaker": ["B"]}, {})["id"]
    assert hand.hit_documents(q, sid)["doc_ids"] == [1, 2]
    s = hand.hit_documents(q, sample={"n": 2, "seed": 3})
    assert s["lines"] == 2 and s["sample"]["n"] == 2 and 1 <= len(s["doc_ids"]) <= 2
