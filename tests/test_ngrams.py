# SPDX-License-Identifier: GPL-3.0-or-later
"""Word lists, n-grams, skip-grams and key n-grams (app/ngrams.py, Corpus.wordlist, Corpus.keywords
with n > 1): values computed by hand, Guthrie et al.'s (2006) skip-gram example, and a brute-force
re-implementation compared on random corpora (every unit, n, number of skipped tokens, sentence
setting and subcorpus)."""
import itertools
import math
from fractions import Fraction

import numpy as np
import pytest

from app import ngrams, stats
from app.corpus import Corpus
from corpus_factory import T, random_docs, write_index


def corpus_of(tmp_path, docs, name="c"):
    return Corpus(write_index(tmp_path / name, docs))


def doc(file, *sents, **meta):
    return {"file": file, "meta": meta, "sents": [T(s) for s in sents]}


def w(text):
    """Untagged words for small fixtures: 'x' -> x/x/NN/NOUN, punctuation -> PUNCT."""
    out = []
    for t in text.split():
        pos = "PUNCT" if t in {".", ",", ";"} else "NUM" if t.isdigit() else "NOUN"
        out.append(f"{t}/{t.lower()}/X/{pos}")
    return " ".join(out)


# ------------------------------------------------------------------ definitions
@pytest.mark.parametrize("n,k", [(1, 0), (2, 0), (2, 3), (3, 2), (4, 1), (5, 3), (6, 2)])
def test_gap_patterns(n, k):
    pats = ngrams.gap_patterns(n, k)
    assert len(pats) == math.comb(n - 1 + k, n - 1)          # gaps g_1..g_{n-1} >= 0 with sum <= k
    assert pats[0] == tuple(range(n))                          # contiguous first
    assert all(p[0] == 0 and p[-1] - (n - 1) <= k and list(p) == sorted(set(p)) for p in pats)


def _counts(c, n, k, unit="words", within_s=True):
    """Every n-gram with its number of occurrences, hapaxes included (ngrams.count)."""
    keep = c.unit_masks[unit]
    keep = np.ones(c.N, bool) if keep is None else keep.copy()
    (res,), dicts, _ = ngrams.count([(c, c.attr("lc"), keep)], n, k, within_s, len(c.lexicon("lc")))
    g = res[0]
    lex = c.lexicon("lc")
    ids = ngrams.decode(g, dicts, len(lex)) if n > 1 else g[:, None]
    out = {}
    for row in ids:
        s = " ".join(lex[i] for i in row)
        out[s] = out.get(s, 0) + 1
    return out


def _ngram_set(c, n, k, unit="words"):
    return sorted(s for s, f in _counts(c, n, k, unit).items() for _ in range(f))


def test_guthrie_example(tmp_path):
    """Guthrie et al. (2006: section 2): 'Insurgents killed in ongoing fighting.'"""
    c = corpus_of(tmp_path, [doc("a.txt", w("Insurgents killed in ongoing fighting ."))])
    assert _ngram_set(c, 2, 0) == sorted(["insurgents killed", "killed in", "in ongoing", "ongoing fighting"])
    assert _ngram_set(c, 2, 2) == sorted([
        "insurgents killed", "insurgents in", "insurgents ongoing", "killed in", "killed ongoing", "killed fighting",
        "in ongoing", "in fighting", "ongoing fighting"])
    assert _ngram_set(c, 3, 0) == sorted(["insurgents killed in", "killed in ongoing", "in ongoing fighting"])
    assert _ngram_set(c, 3, 2) == sorted([
        "insurgents killed in", "insurgents killed ongoing", "insurgents killed fighting", "insurgents in ongoing",
        "insurgents in fighting", "insurgents ongoing fighting", "killed in ongoing", "killed in fighting",
        "killed ongoing fighting", "in ongoing fighting"])
    # with all tokens counted, the full stop is an item too
    assert "fighting ." in _ngram_set(c, 2, 0, unit="tokens")


def test_skipgram_counted_once_per_start(tmp_path):
    """'i want to go to': with up to 2 skipped tokens, 'i want to' occurs at one place (two ways)."""
    c = corpus_of(tmp_path, [doc("a.txt", w("i want to go to")), doc("b.txt", w("i want to"))])
    t = c.ngram_table(None, "lc", "words", 3, 2, True)
    rows = {c.wl_row(t, i)["item"]: c.wl_row(t, i) for i in range(len(t["f"]))}
    assert rows["i want to"]["f"] == 2 and rows["i want to"]["range"] == 2
    assert len(c.hits(rows["i want to"]["cql"])[0]) == 2


def test_boundaries(tmp_path):
    """Documents always break n-grams; sentences by default; tokens outside the unit too."""
    c = corpus_of(tmp_path, [
        doc("1.txt", w("a b c"), w("a b")),
        doc("2.txt", w("c a b , a b 7 c")),
        doc("3.txt", w("c a")),
    ])
    b = _counts(c, 2, 0)
    assert b["a b"] == 4                       # twice in 1.txt, twice in 2.txt
    assert b["c a"] == 2                       # 2.txt and 3.txt, not across the sentences of 1.txt
    assert b["b c"] == 1                       # 1.txt only: never across documents (1.txt -> 2.txt)
    assert b["7 c"] == 1                       # a number is a word
    assert "b a" not in b                      # the comma is not a word, and it breaks the sequence
    assert "b a" not in _counts(c, 2, 1)       # nor can it be skipped
    nos = _counts(c, 2, 0, within_s=False)
    assert nos["c a"] == 3 and nos["b c"] == 1     # across sentences now, still not across documents
    assert _counts(c, 2, 0, unit="tokens")[", a"] == 1
    # "b 7 c": with words, "b c" can skip the number; without numbers, 7 breaks the sequence
    assert _counts(c, 2, 1)["b c"] == 2
    assert _counts(c, 2, 1, unit="nopunctnum")["b c"] == 1
    assert "7 c" not in _counts(c, 2, 0, unit="nopunctnum")
    # the table keeps n-grams seen at least twice; the totals count them all
    t = c.ngram_table(None, "lc", "words", 2, 0, True)
    assert t["occurrences"] == sum(b.values()) and t["types"] == len(b)
    assert sorted(c.wl_row(t, i)["item"] for i in range(len(t["f"]))) == sorted(s for s, f in b.items() if f >= 2)


# ------------------------------------------------------------------ word list, by hand
def test_word_list_by_hand(hand_corpus):
    """lc 'fear' in the hand corpus, words without punctuation: f = 7 in documents of 11, 8, 6 and
    9 words (N = 34): DP = 3/14, DPnorm = 51/196, ARF = 165/34 (worked out in the comments)."""
    c = hand_corpus
    t = c.ngram_table(None, "lc", "words", 1, 0, True)
    assert t["N"] == 34 and t["parts"] == 4
    i = int(np.flatnonzero(t["ids"][:, 0] == c.lex_index("lc")["fear"])[0])
    row = c.wl_row(t, i)
    assert row["f"] == 7 and row["range"] == 4 and row["range_pct"] == 100
    assert row["pm"] == pytest.approx(7 / 34 * 1e6)
    # |3/7-11/34| + |1/7-8/34| + |2/7-6/34| + |1/7-9/34| = (25+22+26+29)/238 = 3/7, DP = 3/14
    assert row["dp"] == pytest.approx(float(Fraction(3, 14)), abs=1e-12)
    assert row["dp_norm"] == pytest.approx(float(Fraction(3, 14) / (1 - Fraction(6, 34))), abs=1e-12)
    # positions among the 34 words: 1 3 5 12 23 24 28; v = 34/7; distances 7 2 2 7 11 1 4 (the
    # first wraps round: 1 + 34 - 28); sum of min(d, v) = 3 v + 9 = 165/7; ARF = 165/7 / v = 165/34
    assert row["arf"] == pytest.approx(165 / 34, abs=1e-12)
    # the same values as the Frequency tool for the query [lc="fear"], counted on words
    fr = c.frequency('[lc="fear"]', unit="words")
    assert fr["summary"]["dispersion"]["dp"] == pytest.approx(row["dp"])
    assert fr["summary"]["arf"] == pytest.approx(row["arf"])
    # every token of the unit is listed once: frequencies sum to N
    assert int(t["f"].sum()) == t["N"]


def test_dp_sparse_equals_dispersion():
    rng = np.random.default_rng(5)
    sizes = rng.integers(0, 60, 40)
    parts = rng.random(40) < 0.8
    parts &= sizes > 0
    for _ in range(50):
        v = rng.integers(0, 6, 40) * (rng.random(40) < 0.4) * parts
        if v.sum() == 0:
            continue
        nz = np.flatnonzero(v)
        got = stats.dp_sparse(np.zeros(len(nz), np.int64), nz, v[nz], np.array([v.sum()]), sizes, parts)
        ref = stats.dispersion(v[parts], sizes[parts])
        for k in ("dp", "dp_norm", "cv", "juilland_d"):
            assert got[k][0] == pytest.approx(ref[k], abs=1e-12), k
        assert got["sd"][0] == pytest.approx(ref["sd"], rel=1e-9)


def test_juilland_d_by_hand():
    """Juilland's D on relative frequencies (Juilland & Chang-Rodríguez 1964; Gries 2008):
    v = (3, 1, 2, 1) in parts of 11, 8, 6, 9 words (lc 'fear' in the hand corpus)."""
    v, n = [Fraction(3), Fraction(1), Fraction(2), Fraction(1)], [11, 8, 6, 9]
    r = [a / b for a, b in zip(v, n)]
    mean = sum(r) / 4
    var = sum((x - mean) ** 2 for x in r) / 4          # population variance
    sd = math.sqrt(var)
    cv = sd / float(mean)
    d = stats.dispersion([3, 1, 2, 1], n)
    assert d["sd"] == pytest.approx(sd * 1e6, rel=1e-12)
    assert d["cv"] == pytest.approx(cv, rel=1e-12)
    assert d["juilland_d"] == pytest.approx(1 - cv / math.sqrt(3), rel=1e-12)
    # bounds: the same relative frequency everywhere -> D = 1, CV = 0; one part -> D = 0
    even = stats.dispersion([2, 4, 6], [10, 20, 30])
    assert even["juilland_d"] == pytest.approx(1) and even["cv"] == pytest.approx(0, abs=1e-12)
    assert stats.dispersion([0, 5, 0, 0], [10, 20, 30, 40])["juilland_d"] == pytest.approx(0, abs=1e-12)


# ------------------------------------------------------------------ brute force
def brute(c, dm, attr, unit, n, k, within_s):
    """Every n-gram by enumeration: {type tuple: {start: True}} -> f, range, DP, DPnorm, ARF."""
    col = c.attr(attr)
    um = c.unit_masks[unit]
    keep = dm[c.doc_id] & (um if um is not None else True)
    rank = np.cumsum(keep) - 1
    N = int(keep.sum())
    occ = {}
    for p in range(c.N):
        for offs in ngrams.gap_patterns(n, k):
            q = p + offs[-1]
            if q >= c.N or not keep[p:q + 1].all():
                continue
            if c.doc_id[p] != c.doc_id[q] or (within_s and c.sent[p] != c.sent[q]):
                continue
            typ = tuple(int(col[p + o]) for o in offs)
            occ.setdefault(typ, set()).add(p)
    sizes = np.array([keep[c.doc_starts[d]:c.doc_starts[d + 1]].sum() for d in range(c.n_docs)])
    parts = dm & (sizes > 0)
    out = {}
    for typ, starts in occ.items():
        starts = sorted(starts)
        f = len(starts)
        if n > 1 and f < 2:
            continue
        per_doc = np.bincount(c.doc_id[starts], minlength=c.n_docs)
        disp = stats.dispersion(per_doc[parts], sizes[parts])
        _, _, arf = stats.arf_grouped(np.zeros(f, np.int64), rank[starts], N)
        out[typ] = (f, int((per_doc > 0).sum()), disp["dp"] if disp else None, disp["dp_norm"] if disp else None,
                    float(arf[0]), disp["juilland_d"] if disp else None, disp["cv"] if disp else None)
    return out, N


@pytest.mark.parametrize("unit", ["tokens", "words", "nopunctnum"])
@pytest.mark.parametrize("n,k", [(1, 0), (2, 0), (3, 0), (2, 2), (3, 1), (4, 2)])
def test_matches_brute_force(tmp_path_factory, unit, n, k):
    c = _small_random(tmp_path_factory)
    for within_s, sub in ((True, None), (False, "B")):
        dm = c.doc_mask(None)
        if sub:
            dm = dm & np.array([d.get("speaker") == sub for d in c.docs])
        exp, N = brute(c, dm, "lc", unit, n, k, within_s)
        t = ngrams.table(c, dm, "lc", unit, n, k, within_s)
        assert t["N"] == N
        got = {tuple(int(x) for x in t["ids"][i]): (int(t["f"][i]), int(t["range"][i]), float(t["dp"][i]),
                                                     float(t["dp_norm"][i]), float(t["arf"][i]),
                                                     float(t["juilland_d"][i]), float(t["cv"][i]))
               for i in range(len(t["f"]))}
        assert got.keys() == exp.keys()
        for typ, (f, r, dp, dpn, arf, d, cv) in exp.items():
            g = got[typ]
            assert g[:2] == (f, r)
            assert g[2] == pytest.approx(dp, abs=1e-12) and g[3] == pytest.approx(dpn, abs=1e-12)
            assert g[4] == pytest.approx(arf, abs=1e-9)
            assert g[5] == pytest.approx(d, abs=1e-9) and g[6] == pytest.approx(cv, rel=1e-9)


_SMALL = {}


def _small_random(tmp_path_factory):
    if "c" not in _SMALL:
        docs = random_docs(n_docs=12, seed=7)
        _SMALL["c"] = Corpus(write_index(tmp_path_factory.mktemp("ng") / "small", docs))
    return _SMALL["c"]


# ------------------------------------------------------------------ concordance of a row
@pytest.mark.parametrize("unit", ["tokens", "words", "nopunctnum"])
@pytest.mark.parametrize("n,k", [(1, 0), (2, 0), (3, 0), (2, 1), (2, 2), (3, 2)])
def test_row_query_finds_every_occurrence(random_corpus, unit, n, k):
    """The CQL of a row has as many hits as the row's frequency."""
    res = random_corpus.wordlist(None, "lc", unit, n, k, True, page_size=40)
    assert res["rows"]
    for r in res["rows"]:
        assert len(random_corpus.hits(r["cql"])[0]) == r["f"], r


# ------------------------------------------------------------------ listing
def test_listing_filters_sorts_pages(random_corpus):
    c = random_corpus
    full = c.wordlist(None, "lc", "words", 2, 0, True, page_size=1000)
    rows = full["rows"]
    assert full["total"] == len(rows) and all(r["f"] >= 2 for r in rows)
    assert [r["f"] for r in rows] == sorted((r["f"] for r in rows), reverse=True)
    # pages are consecutive slices of the same order
    p1 = c.wordlist(None, "lc", "words", 2, 0, True, page_size=7)
    p2 = c.wordlist(None, "lc", "words", 2, 0, True, page=2, page_size=7)
    assert [r["item"] for r in p1["rows"] + p2["rows"]] == [r["item"] for r in rows[:14]]
    assert p1["pages"] == math.ceil(full["total"] / 7)
    # filters
    f = c.wordlist(None, "lc", "words", 2, 0, True, min_freq=8, min_range=6, item_regex="the .*", page_size=1000)
    assert f["rows"] and all(r["f"] >= 8 and r["range"] >= 6 and r["item"].startswith("the ") for r in f["rows"])
    assert f["total"] == sum(1 for r in rows if r["f"] >= 8 and r["range"] >= 6 and r["item"].startswith("the "))
    # sorts
    by_item = c.wordlist(None, "lc", "words", 1, sort="item", page_size=1000)["rows"]
    assert [r["item"] for r in by_item] == sorted((r["item"] for r in by_item), key=lambda s: (s.casefold(), s))
    by_dp = c.wordlist(None, "lc", "words", 1, sort="dp", page_size=1000)["rows"]
    assert [r["dp"] for r in by_dp] == sorted(r["dp"] for r in by_dp)
    by_range = c.wordlist(None, "lc", "words", 1, sort="range", page_size=1000)["rows"]
    assert [r["range"] for r in by_range] == sorted((r["range"] for r in by_range), reverse=True)
    # n-grams seen once are never listed, even with min_freq 1
    assert c.wordlist(None, "lc", "words", 3, 0, True, min_freq=1)["summary"]["min_freq"] == 2


def test_word_list_equals_frequency_counts(random_corpus):
    """n = 1: the frequencies and ranges of _freqs / _docfreqs (used by Keywords)."""
    c = random_corpus
    for attr in ("lc", "lemma", "tag"):
        for unit in ("tokens", "words", "nopunctnum", "alpha"):
            t = c.ngram_table(None, attr, unit, 1, 0, True)
            f = c._freqs(None, attr, unit)
            df, _ = c._docfreqs(None, attr, unit)
            assert np.array_equal(t["ids"][:, 0], np.flatnonzero(f))
            assert np.array_equal(t["f"], f[f > 0]) and np.array_equal(t["range"], df[f > 0])


def test_errors(random_corpus):
    c = random_corpus
    with pytest.raises(ValueError, match="between 1 and 6"):
        c.wordlist(n=7)
    with pytest.raises(ValueError, match="2 items or more"):
        c.wordlist(n=1, skip=1)
    with pytest.raises(ValueError, match="Invalid item filter"):
        c.wordlist(item_regex="(")
    with pytest.raises(ValueError, match="Unknown attribute"):
        c.wordlist(attr="nope")
    with pytest.raises(ValueError, match="Unknown sort"):
        c.wordlist(sort="nope")


def test_too_many_occurrences(random_corpus, monkeypatch):
    monkeypatch.setattr(ngrams, "MAX_OCCURRENCES", 100)
    with pytest.raises(ValueError, match="Too many n-gram occurrences"):
        random_corpus.wordlist(n=3, skip=3, sort="arf")


def test_cache_follows_exclusions(tmp_path):
    c = Corpus(write_index(tmp_path / "x", random_docs(n_docs=9, seed=2)))
    before = c.wordlist(n=2)["summary"]
    c.set_exclusions(add={c.docs[0]["file"]: "test"})
    after = c.wordlist(n=2)["summary"]
    assert after["N"] < before["N"] and after["parts"] == before["parts"] - 1
    c.set_exclusions(clear=True)
    assert c.wordlist(n=2)["summary"] == before


# ------------------------------------------------------------------ key n-grams
def _brute_counts(c, dm, n, k, unit="nopunctnum", attr="lc"):
    occ, _ = brute_all(c, dm, attr, unit, n, k)
    return occ


def brute_all(c, dm, attr, unit, n, k, within_s=True):
    """Occurrence counts and document sets of every n-gram (hapaxes included), as strings."""
    col, lex = c.attr(attr), c.lexicon(attr)
    um = c.unit_masks[unit]
    keep = dm[c.doc_id] & (um if um is not None else True)
    f, docs = {}, {}
    for p in range(c.N):
        found = set()
        for offs in ngrams.gap_patterns(n, k):
            q = p + offs[-1]
            if q >= c.N or not keep[p:q + 1].all() or c.doc_id[p] != c.doc_id[q] or \
                    (within_s and c.sent[p] != c.sent[q]):
                continue
            found.add(" ".join(lex[int(col[p + o])] for o in offs))
        for s in found:
            f[s] = f.get(s, 0) + 1
            docs.setdefault(s, set()).add(int(c.doc_id[p]))
    return f, docs


@pytest.mark.parametrize("basis", ["tokens", "texts"])
@pytest.mark.parametrize("n,k", [(2, 0), (3, 1)])
def test_key_ngrams_against_rest(tmp_path_factory, basis, n, k):
    c = _small_random(tmp_path_factory)
    sid = c.save_subcorpus("A docs", filters={"speaker": ["A"]})["id"]
    fm = c.doc_mask(sid)
    rm = c.doc_mask(None) & ~fm
    fa, da = brute_all(c, fm, "lc", "nopunctnum", n, k)
    fb, db = brute_all(c, rm, "lc", "nopunctnum", n, k)
    res = c.keywords(focus=sid, n=n, skip=k, basis=basis, p_max=1, bonferroni=False, min_freq=2, limit=10000,
                     direction="both")
    if basis == "texts":
        a = {s: len(v) for s, v in da.items()}
        b = {s: len(v) for s, v in db.items()}
        cc, dd = int(fm.sum()), int(rm.sum())
    else:
        a, b = fa, fb
        cc, dd = sum(fa.values()), sum(fb.values())
    assert res["focus_size"] == cc and res["ref_size"] == dd
    items = {s for s in set(a) | set(b) if a.get(s, 0) >= 2 or b.get(s, 0) >= 2}
    assert res["n_tests"] == len(items)
    got = {r["item"]: r for r in res["rows"]}
    assert got.keys() <= items and len(got) == res["n_significant"]
    for s, r in got.items():
        assert (r["focus"], r["ref"]) == (a.get(s, 0), b.get(s, 0))
        st = stats.keyness(np.array([r["focus"]]), np.array([r["ref"]]), cc, dd)
        assert r["ll"] == pytest.approx(float(st["ll"][0])) and r["log_ratio"] == pytest.approx(float(st["log_ratio"][0]))
        assert len(c.hits(r["cql"], sid)[0]) == fa.get(s, 0)
    c.delete_subcorpus(sid)


def test_key_ngrams_against_another_corpus(tmp_path):
    c1 = Corpus(write_index(tmp_path / "one", random_docs(n_docs=10, seed=11)))
    docs2 = random_docs(n_docs=10, seed=12)
    for d in docs2[:4]:   # items unknown in the focus corpus
        d["sents"].append(T("zebra/zebra/NN/NOUN crossing/cross/VBG/VERB zebra/zebra/NN/NOUN crossing/cross/VBG/VERB"))
    c2 = Corpus(write_index(tmp_path / "two", docs2))
    res = c1.keywords(ref_type="corpus", ref_corpus=c2, n=2, p_max=1, bonferroni=False, min_freq=1, limit=10000,
                      direction="both")
    fa, _ = brute_all(c1, c1.doc_mask(None), "lc", "nopunctnum", 2, 0)
    fb, _ = brute_all(c2, c2.doc_mask(None), "lc", "nopunctnum", 2, 0)
    assert res["focus_size"] == sum(fa.values()) and res["ref_size"] == sum(fb.values())
    got = {r["item"]: (r["focus"], r["ref"]) for r in res["rows"]}
    assert "zebra crossing" not in got and "crossing zebra" not in got
    known = set(c1.lexicon("lc"))
    expected = {s for s in set(fa) | set(fb) if all(x in known for x in s.split())}
    assert set(got) == expected
    assert all(got[s] == (fa.get(s, 0), fb.get(s, 0)) for s in got)


def test_key_ngrams_refuse_a_list(random_corpus):
    with pytest.raises(ValueError, match="not a frequency list"):
        random_corpus.keywords(ref_type="list", ref_list="x.csv", n=2)


def test_keywords_n1_unchanged(random_corpus):
    """n = 1 keeps the original keywords path (no cql column, same rows)."""
    sid = random_corpus.list_subcorpora()[0]["id"] if random_corpus.list_subcorpora() else None
    if sid is None:
        sid = random_corpus.save_subcorpus("B only", filters={"speaker": ["B"]})["id"]
    r1 = random_corpus.keywords(focus=sid)
    r2 = random_corpus.keywords(focus=sid, n=1, skip=0)
    assert r1 == r2 and "cql" not in (r1["rows"][0] if r1["rows"] else {})
