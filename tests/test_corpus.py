"""Corpus-level analyses on the synthetic corpora: sizes, frequency, diversity, duplicates, memory."""
import gc
import weakref

import numpy as np
import pytest

approx = pytest.approx


def test_counting_units(hand_corpus):
    u = hand_corpus.info()["units"]
    assert u["tokens"] == 41
    assert u["words"] == 34                     # 7 punctuation tokens
    # letters only = spaCy is_alpha on default tokenisation: U.S. does not count,
    # God-fearing counts twice (God / - / fearing)
    assert u["alpha"] == 34 - 1 + 1


def test_columns_are_narrowed_without_changing_ids(hand_corpus, tmp_path):
    c = hand_corpus
    assert c.attr("pos").dtype == np.uint8 and c.attr("word").dtype == np.uint8
    raw = np.load(c.data_dir / "index" / "word.npy")
    assert raw.dtype == np.int32 and np.array_equal(raw, c.attr("word"))


def test_frequency_by_attribute(hand_corpus):
    r = hand_corpus.frequency('[lemma="fear"]', attr="speaker")
    rows = {x["value"]: x for x in r["rows"]}
    assert {k: v["hits"] for k, v in rows.items()} == {"A": 3, "B": 3, "C": 1}
    assert {k: v["size"] for k, v in rows.items()} == {"A": 13, "B": 18, "C": 10}
    assert r["summary"]["total"] == 7
    assert sum(x["expected"] for x in r["rows"]) == approx(7)


def test_lexical_diversity_matches_brute_force(random_corpus):
    c, W = random_corpus, 20
    r = c.lexical_diversity(attr="lc", unit="words", window=W)
    lc = np.asarray(c.attr("lc"))
    for row in r["docs"][:15]:
        d = row["doc"]
        a, b = c.doc_starts[d], c.doc_starts[d + 1]
        toks = [t for t, p in zip(lc[a:b], c.is_punct[a:b]) if not p]
        assert row["tokens"] == len(toks)
        assert row["types"] == len(set(toks))
        if len(toks) >= W:
            mattr = np.mean([len(set(toks[i:i + W])) / W for i in range(len(toks) - W + 1)])
            assert row["mattr"] == approx(mattr)        # Covington & McFall (2010)
        else:
            assert row["mattr"] is None


def test_duplicates_finds_the_exact_copy(random_corpus):
    r = random_corpus.find_duplicates()
    files = [{d["file"] for d in cl["docs"]} for cl in r["clusters"]]
    assert {"A/2000_000.txt", "A/2000_000-1.txt"} in files


def test_exclusions_remove_documents_everywhere(random_corpus):
    c = random_corpus
    before = len(c.hits('[lemma="fear"]')[0])
    f = c.docs[0]["file"]
    n0 = int(((np.asarray(c.attr("lemma"))[c.doc_starts[0]:c.doc_starts[1]]) ==
              c.lex_index("lemma")["fear"]).sum())
    c.set_exclusions(add={f: "test"})
    try:
        assert len(c.hits('[lemma="fear"]')[0]) == before - n0
    finally:
        c.set_exclusions(remove=[f])
    assert len(c.hits('[lemma="fear"]')[0]) == before


def test_keywords_rows_are_consistent_with_stats(random_corpus):
    from app import stats
    c = random_corpus
    sid = c.save_subcorpus("speaker A", {"speaker": ["A"]}, {})["id"]
    try:
        r = c.keywords(focus=sid, min_freq=1, p_max=1.0, bonferroni=False, direction="both")
        row = r["rows"][0]
        k = stats.keyness([row["focus"]], [row["ref"]], r["focus_size"], r["ref_size"])
        assert row["ll"] == approx(float(k["ll"][0]))
    finally:
        c.delete_subcorpus(sid)


def test_unloaded_corpus_is_freed(tmp_path):
    """Regression: functools.lru_cache on Matcher._table kept every corpus alive."""
    from corpus_factory import HAND_DOCS, write_index
    from app.corpus import Corpus
    c = Corpus(write_index(tmp_path / "c", HAND_DOCS))
    c.hits('[lemma="fear"]')
    ref = weakref.ref(c)
    del c
    gc.collect()
    assert ref() is None
