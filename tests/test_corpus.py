# SPDX-License-Identifier: GPL-3.0-or-later
"""Corpus-level analyses on the synthetic corpora: sizes, frequency, diversity, duplicates, memory."""
import gc
import weakref

import numpy as np
import pytest

from app import stats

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


def test_similar_words_model_is_ppmi_cosine(random_corpus):
    """Distributional thesaurus against a dense brute-force computation of Levy, Goldberg & Dagan (2015):
    PPMI(w, c) = max(0, ln(P(w, c) / (P(w) P_alpha(c)))), P_alpha(c) = f(c)^0.75 / sum f^0.75, rows L2-normalised."""
    c = random_corpus
    W, mf = 3, 5
    model = c._dist_model(c.doc_mask(None), W, mf)
    lmap, _ = c._lemma_lc()
    keep = c.doc_mask(None)[c.doc_id] & (c._pclass >= 0) & c.is_alpha
    lem = lmap[c._cols["lemma"]][keep]
    item = lem * 4 + c._pclass[keep]
    sent = c.sent[keep]
    it_u, it_n = np.unique(item, return_counts=True)
    cx_u, cx_n = np.unique(lem, return_counts=True)
    cand, ctx = it_u[it_n >= mf], cx_u[cx_n >= mf]
    ci = {int(k): i for i, k in enumerate(cand)}
    cx = {int(k): i for i, k in enumerate(ctx)}
    C = np.zeros((len(cand), len(ctx)))
    n = len(item)
    for i in range(n):
        if int(item[i]) not in ci:
            continue
        for j in range(max(0, i - W), min(n, i + W + 1)):
            if j != i and sent[j] == sent[i] and int(lem[j]) in cx:
                C[ci[int(item[i])], cx[int(lem[j])]] += 1
    T = C.sum()
    pa = C.sum(0) ** 0.75
    pa /= pa.sum()
    with np.errstate(all="ignore"):
        P = np.log((C / T) / ((C.sum(1, keepdims=True) / T) * pa[None, :]))
    P[~np.isfinite(P) | (P < 0)] = 0
    norm = np.linalg.norm(P, axis=1, keepdims=True)
    P /= np.where(norm > 0, norm, 1)
    assert np.array_equal(model["cand"], cand)
    M = model["M"].toarray()
    assert M == approx(P, abs=1e-12)
    assert M @ M.T == approx(P @ P.T, abs=1e-12)               # cosine similarities


def test_collocations_with_undefined_log_likelihood_are_json_safe(random_corpus):
    import json
    c = random_corpus
    r = c.collocations('[pos="NOUN"]', attr="lemma", min_fab=1, min_fb=1, sort="ll", limit=1000)
    json.dumps(r, allow_nan=False)                              # what the API serialises
    bad = [x for x in r["rows"] if x["ll"] is None]
    assert bad, "a broad node should give co-occurrence counts above f_B"
    assert all(x["f_ab"] > r["f_a"] or x["f_ab"] > x["f_b"] for x in bad)
    assert all(x["ll"] is not None for x in r["rows"][:len(r["rows"]) - len(bad)])   # undefined values sort last
    g = c.collocations_by_group('[pos="NOUN"]', attr="lemma", group_attr="speaker", sort="ll", min_fab=1, min_fb=1)
    json.dumps(g, allow_nan=False)
    f = c.fluctuation('[pos="NOUN"]', time_attr="year", stat="ll", min_fab=1, min_node=1)
    json.dumps(f, allow_nan=False)


def test_keywords_both_directions_sorted_by_simple_maths(random_corpus):
    c = random_corpus
    sid = c.save_subcorpus("speaker B", {"speaker": ["B"]}, {})["id"]
    try:
        r = c.keywords(focus=sid, min_freq=1, p_max=1.0, bonferroni=False, direction="both", sort="simple_maths")
        mag = [abs(np.log(x["simple_maths"])) for x in r["rows"]]
        assert mag == sorted(mag, reverse=True)                 # distance from 1 on a log scale, both sides
        assert any(x["simple_maths"] < 1 for x in r["rows"]) and any(x["simple_maths"] > 1 for x in r["rows"])
    finally:
        c.delete_subcorpus(sid)


def test_over_time_and_compare_are_json_safe_for_a_flat_series(hand_corpus):
    import json
    c = hand_corpus
    r = c.over_time('[lemma="zzz"]', time_attr="year", n_boot=200)     # no hits: every period at 0 pm
    json.dumps(r, allow_nan=False)
    assert r["trend"]["tau"] is None
    json.dumps(c.compare('[lemma="fear"]', group_attr="speaker", n_boot=200), allow_nan=False)


@pytest.mark.parametrize("left,right,within_s,punct", [(3, 2, True, True), (5, 5, False, False), (0, 4, True, False)])
def test_span_table_matches_brute_force(random_corpus, left, right, within_s, punct):
    """Evert (2008): sample = counted tokens minus node tokens; R1 = sample tokens in the union of the spans."""
    c = random_corpus
    s, e = c.hits('[lemma="fear"] | [lc="the"] [pos="NOUN"]')
    sample = c._unit_tokens(c.doc_mask(None), "tokens")
    o11, r1, c1, n = c._span_table(s, e, "lemma", left, right, within_s, punct, sample)
    node = set()
    for a, b in zip(s.tolist(), e.tolist()):
        node.update(range(a, b))
    keep = [p for p in range(c.N) if p not in node and not (punct and c.is_punct[p])]
    span = set()
    for a, b in zip(s.tolist(), e.tolist()):
        for p in list(range(a - left, a)) + list(range(b, b + right)):
            if 0 <= p < c.N and c.doc_id[p] == c.doc_id[a] and (not within_s or c.sent[p] == c.sent[a]):
                span.add(p)
    inside = [p for p in keep if p in span]
    col = c._cols["lemma"]
    V = len(c._lex["lemma"])
    assert n == len(keep) and r1 == len(inside)
    assert list(c1) == list(np.bincount(col[keep], minlength=V))
    assert list(o11) == list(np.bincount(col[inside], minlength=V))


def test_span_counting_in_every_collocation_view(random_corpus):
    import json
    c = random_corpus
    r = c.collocations('[pos="NOUN"]', attr="lemma", min_fab=1, min_fb=1, sort="ll", limit=1000, expected="span")
    assert r["expected"] == "span" and r["rows"]
    assert all(x["ll"] is not None and x["ll"] >= 0 for x in r["rows"])      # the table is always valid
    assert all(x["f_ab"] <= x["f_b"] for x in r["rows"])
    ske = {x["item"]: x for x in c.collocations('[pos="NOUN"]', attr="lemma", min_fab=1, min_fb=1, limit=1000)["rows"]}
    assert all(x["f_ab"] <= ske[x["item"]]["f_ab"] for x in r["rows"] if x["item"] in ske)   # overlaps counted once
    g = c.collocations_by_group('[lemma="fear"]', attr="lemma", group_attr="speaker", sort="mi", min_fab=1, min_fb=1,
                                expected="span")
    json.dumps(g, allow_nan=False)
    f = c.fluctuation('[lemma="fear"]', time_attr="year", stat="ll", min_fab=1, min_node=1, expected="span")
    json.dumps(f, allow_nan=False)
    # span-based counting must rank collocates in each period as Sketch Engine counting does
    # (it used to compute the scores and then list none)
    fs = c.fluctuation('[lemma="fear"]', time_attr="year", stat="ll", min_fab=1, min_node=1)
    for p, q in zip(f["periods"], fs["periods"]):
        assert bool(p["collocates"]) == bool(q["collocates"])
        sc = [x["score"] for x in p["collocates"]]
        assert sc == sorted(sc, reverse=True)
    assert any(p["collocates"] for p in f["periods"]) and f["classes"]
    with pytest.raises(ValueError):
        c.collocations('[lemma="fear"]', expected="other")


def _brute_positions(c, s, unit):
    """Position of each hit in its document, in the unit's tokens, by walking the document."""
    um = c.unit_masks[unit]
    out = []
    for p in s.tolist():
        d = int(c.doc_id[p])
        ds = int(c.doc_starts[d])
        kept = [q for q in range(ds, p + 1) if um is None or um[q]]
        out.append(max(len(kept) - 1, 0))
    return out


@pytest.mark.parametrize("unit", ["tokens", "words"])
def test_dispersion_plot_matches_brute_force(random_corpus, unit):
    c = random_corpus
    q = '[lemma="fear"] | [pos="NOUN"]'
    r = c.frequency(q, by="doc_attr", attr="speaker", unit=unit)
    s, _ = c.hits(q)
    pos = _brute_positions(c, s, unit)
    ud = c.udoc(unit)
    plot = r["plot"]
    B = plot["bins"]
    assert [l["label"] for l in plot["lanes"]] == [x["value"] for x in r["rows"]]
    for lane in plot["lanes"]:
        docs = [d for d in range(c.n_docs) if c.docs[d].get("speaker", "") == lane["label"]]
        off, o = {}, 0
        for d in docs:
            off[d] = o
            o += int(ud[d])
        assert lane["size"] == o and lane["docs"] == len(docs)
        cnt = {}
        for p, start in zip(pos, s.tolist()):
            d = int(c.doc_id[start])
            if d in off:
                b = min((off[d] + p) * B // o, B - 1)
                cnt[b] = cnt.get(b, 0) + 1
        assert lane["bins"] == [[b, cnt[b]] for b in sorted(cnt)]
        assert lane["hits"] == sum(cnt.values()) == next(x["hits"] for x in r["rows"] if x["value"] == lane["label"])
        assert lane["doc_starts"] == sorted({off[d] * B // o for d in docs[1:]})
    # documents: the bins of each document, and the whole selection as one lane
    r = c.frequency(q, by="doc", unit=unit)
    assert r["row_bins"] == c.ROW_BINS and len(r["plot"]["lanes"]) == 1
    assert r["plot"]["lanes"][0]["hits"] == len(s) and r["plot"]["lanes"][0]["size"] == int(ud.sum())
    for row in r["rows"]:
        d = row["doc"]
        cnt = {}
        for p, start in zip(pos, s.tolist()):
            if int(c.doc_id[start]) == d:
                b = min(p * c.ROW_BINS // int(ud[d]), c.ROW_BINS - 1)
                cnt[b] = cnt.get(b, 0) + 1
        assert row["bins"] == [[b, cnt[b]] for b in sorted(cnt)]
        assert sum(x[1] for x in row["bins"]) == row["hits"]


def test_frequency_documents_without_hits(random_corpus):
    import json
    c = random_corpus
    with_hits = c.frequency('[lemma="fear"]', by="doc")
    every = c.frequency('[lemma="fear"]', by="doc", zero_docs=True)
    json.dumps(every, allow_nan=False)
    assert all(r["hits"] > 0 for r in with_hits["rows"])
    assert len(every["rows"]) == every["summary"]["docs_total"] == c.n_docs
    assert every["rows"][:len(with_hits["rows"])] == with_hits["rows"]           # documents with hits first
    assert all(r["hits"] == 0 and r["pm"] == 0 and r["bins"] == [] for r in every["rows"][len(with_hits["rows"]):])
    few = c.frequency('[lemma="fear"]', by="doc", zero_docs=True, limit=3)
    assert len(few["rows"]) == few["summary"]["docs_listed"] == 3 and few["summary"]["docs_total"] == c.n_docs
    none = c.frequency('[lemma="zzzz"]', by="doc", zero_docs=True)
    assert none["summary"]["total"] == 0 and all(l["bins"] == [] for l in none["plot"]["lanes"])
    json.dumps(none, allow_nan=False)


def test_over_time_interval_never_collapses_with_no_hits(random_corpus):
    """With no hit in a period, the percentile bootstrap gives [0, 0]; the interval is widened to the
    exact Poisson interval of the count (Garwood 1936): [0, 3.689 / Z], so a period without hits is not
    shown as known exactly, nor as a trough merely because its interval has no width."""
    r = random_corpus.over_time('[lemma="zzz"]', time_attr="year", n_boot=200)
    rows = [x for x in r["rows"] if x["ci_lo"] is not None]
    assert rows
    for x in rows:
        assert x["ci_lo"] == 0.0
        assert x["ci_hi"] == pytest.approx(3.6888794541139363 / x["size"] * 1e6)
        assert x["ci_poisson"] and x["status"] == ""
    # with hits: each bound is at least as wide as the Poisson bound of the pooled count
    r = random_corpus.over_time('[lemma="fear"]', time_attr="year", n_boot=200)
    for x in r["rows"]:
        if x["ci_lo"] is None:
            continue
        lo, hi = stats.poisson_ci(x["hits"])
        assert x["ci_lo"] <= lo / x["size"] * 1e6 + 1e-9 and x["ci_hi"] >= hi / x["size"] * 1e6 - 1e-9
        assert x["ci_lo"] <= x["pm"] <= x["ci_hi"]
