# SPDX-License-Identifier: GPL-3.0-or-later
"""Association measures of Brezina, McEnery & Wattam (2015) and Gries (2013), computed by hand from 2×2
tables, and the collocation parameters notation (CPN) of the Collocations page."""
import json
import math

import numpy as np
import pytest
from pytest import approx

from app import stats


def _one(d):
    return {k: float(np.asarray(v)[0]) for k, v in d.items()}


# O11 = 10, R1 = 50, C1 = 40, N = 1000 -> O12 = 40, O21 = 30, O22 = 920, R2 = 950, C2 = 960, E11 = 2
HAND = {
    "mu": 5.0,                                   # 10 / 2
    "mi": math.log2(5),
    "mi2": math.log2(50),                        # log2(100 / 2)
    "z": 8 / math.sqrt(2),                       # (10 - 2) / sqrt(2)
    "log_ratio": math.log2(19 / 3),              # (10/50) / (30/950) = 0.2 * 95/3
    "ms": 0.2,                                   # min(10/50, 10/40)
    "delta_p": 16 / 95,                          # 10/50 - 30/950
    "delta_p_rev": 5 / 24,                       # 10/40 - 40/960
    "freq": 10.0,
}


def test_measures_by_hand_sketch_engine_counting():
    st = _one(stats.association(np.array([10]), 50, np.array([40]), 1000))
    for k, v in HAND.items():
        assert st[k] == approx(v, rel=1e-12), k
    assert st["dice"] == approx(20 / 90)                         # 2 * 10 / (50 + 40)
    assert st["logdice"] == approx(14 + math.log2(st["dice"]))


def test_measures_by_hand_span_counting():
    # the same table from Evert's (2008) span-based counts; Dice keeps the node and collocate frequencies
    st = _one(stats.association_span(np.array([10]), 50, np.array([40]), 1000, 7, np.array([45])))
    for k, v in HAND.items():
        assert st[k] == approx(v, rel=1e-12), k
    assert st["dice"] == approx(20 / 52)
    assert st["logdice"] == approx(14 + math.log2(20 / 52))


def test_log_ratio_zero_cell_replaced_by_half():
    # O21 = 0 (every collocate token is near the node): Hardie (2014) replaces the zero by 0.5
    st = _one(stats.association(np.array([5]), 50, np.array([5]), 1000))
    assert st["log_ratio"] == approx(math.log2((5 / 50) / (0.5 / 950)))
    assert st["ms"] == approx(0.1) and st["delta_p_rev"] == approx(1.0 - 45 / 995)


def test_delta_p_equals_the_determinant_formula():
    # Delta P = (O11 O22 - O12 O21) / (R1 R2), and the reverse direction divides by C1 C2 (Gries 2013)
    rng = np.random.default_rng(3)
    a, b, c, d = (rng.integers(1, 500, 200).astype(float) for _ in range(4))
    n = a + b + c + d
    for i in range(200):
        st = _one(stats.table_measures([a[i]], [a[i] + b[i]], [a[i] + c[i]], n[i], a[i] + b[i], [a[i] + c[i]], [True]))
        det = a[i] * d[i] - b[i] * c[i]
        assert st["delta_p"] == approx(det / ((a[i] + b[i]) * (c[i] + d[i])), rel=1e-9, abs=1e-12)
        assert st["delta_p_rev"] == approx(det / ((a[i] + c[i]) * (b[i] + d[i])), rel=1e-9, abs=1e-12)
        e11 = (a[i] + b[i]) * (a[i] + c[i]) / n[i]
        assert st["z"] == approx((a[i] - e11) / math.sqrt(e11))
        assert st["log_ratio"] == approx(math.log2((a[i] / (a[i] + b[i])) / (c[i] / (c[i] + d[i]))))


def test_invalid_sketch_engine_table():
    # 60 window positions around 50 node hits: O12 < 0, so the measures that need it are undefined
    st = _one(stats.association(np.array([60]), 50, np.array([80]), 1000))
    for k in ("ll", "log_ratio", "ms", "delta_p", "delta_p_rev"):
        assert math.isnan(st[k]), k
    for k in ("mu", "mi2", "z", "dice", "logdice", "mi", "t", "freq"):
        assert math.isfinite(st[k]), k


def test_cpn_strings():
    # the example of Brezina, McEnery & Wattam (2015)
    assert stats.cpn("mi2", "ske", 3, 5, 5, 5, 1, ["function words removed"]) == \
        "4a-MI2(3), L5-R5, C5-NC1; function words removed"
    assert stats.cpn("logdice", "ske", None, 3, 0, 2, 4) == "9a-LogDice(no cut-off), L3-R0, C2-NC4; no filter"
    assert stats.cpn("freq", "ske", 10, 5, 5, 1, 1) == "1-Freq(10), L5-R5, C1-NC1; no filter"
    assert stats.cpn("delta_p_rev", "span", 0.25, 4, 4, 3, 3, ["lemmas"]) == \
        "13-Delta P node|collocate(0.25), L4-R4, C3-NC3; lemmas, span-based counting (Evert 2008)"
    assert set(stats.CPN_STATS) <= set(stats.association(np.array([1]), 1, np.array([1]), 10))


@pytest.mark.parametrize("expected", ["ske", "span"])
def test_collocation_rows_cut_off_and_cpn(random_corpus, expected):
    c = random_corpus
    q = '[pos="NOUN"]'
    base = c.collocations(q, attr="lemma", min_fab=1, min_fb=1, sort="mi2", limit=10000, expected=expected)
    json.dumps(base, allow_nan=False)
    assert base["sort"] == "mi2" and base["candidates"] == len(base["rows"])
    v = [r["mi2"] for r in base["rows"]]
    assert v == sorted(v, reverse=True)
    # every measure of a row from its own 2×2 table
    r = base["rows"][0]
    if expected == "ske":
        o11, r1, c1, n = r["f_ab"], base["f_a"], r["f_b"], base["n"]
    else:
        o11, r1, n = r["f_ab"], base["span_tokens"], base["sample"]
        c1 = int(c._span_table(*c.hits(q), "lemma", 5, 5, True, True,
                               c._unit_tokens(c.doc_mask(None), "tokens"))[2][c.lex_index("lemma")[r["item"]]])
    e11 = r1 * c1 / n
    assert r["mu"] == approx(o11 / e11) and r["mi2"] == approx(math.log2(o11 ** 2 / e11))
    assert r["z"] == approx((o11 - e11) / math.sqrt(e11))
    assert r["dice"] == approx(2 ** (r["logdice"] - 14))
    # cut-off: the rows at or above it, in the same order
    cut = v[len(v) // 2]
    high = c.collocations(q, attr="lemma", min_fab=1, min_fb=1, sort="mi2", limit=10000, expected=expected, min_stat=cut)
    assert [x["item"] for x in high["rows"]] == [x["item"] for x in base["rows"] if x["mi2"] >= cut]
    assert high["candidates"] == len(high["rows"])
    letter = "a" if expected == "ske" else ""
    assert high["cpn"].startswith(f"4{letter}-MI2({cut:g}), L5-R5, C1-NC1; lemmas, within sentences, punctuation excluded")
    assert ("span-based counting (Evert 2008)" in high["cpn"]) == (expected == "span")
    # limit: the top rows, but the number of collocates above the cut-off is still reported
    top = c.collocations(q, attr="lemma", min_fab=1, min_fb=1, sort="mi2", limit=5, expected=expected, min_stat=cut)
    assert [x["item"] for x in top["rows"]] == [x["item"] for x in high["rows"][:5]]
    assert top["candidates"] == high["candidates"]


def test_collocations_sorted_by_frequency_and_delta_p(random_corpus):
    c = random_corpus
    r = c.collocations('[lemma="fear"]', attr="lemma", min_fab=1, min_fb=1, sort="freq", limit=1000,
                       within_s=False, exclude_punct=False)
    f = [x["f_ab"] for x in r["rows"]]
    assert f == sorted(f, reverse=True) and "freq" not in r["rows"][0]
    assert r["cpn"] == "1-Freq(no cut-off), L5-R5, C1-NC1; lemmas"
    r = c.collocations('[lemma="fear"]', attr="lemma", min_fab=1, min_fb=1, sort="delta_p", limit=1000)
    d = [x["delta_p"] for x in r["rows"] if x["delta_p"] is not None]
    assert d == sorted(d, reverse=True)
    assert all(x["delta_p"] is None for x in r["rows"][len(d):])          # undefined values sort last


def test_unknown_measure_is_refused_everywhere(random_corpus):
    c = random_corpus
    with pytest.raises(ValueError, match="Unknown association measure"):
        c.collocations('[lemma="fear"]', sort="bogus")
    with pytest.raises(ValueError, match="Unknown association measure"):
        c.collocations_by_group('[lemma="fear"]', group_attr="speaker", sort="bogus")
    with pytest.raises(ValueError, match="Unknown association measure"):
        c.fluctuation('[lemma="fear"]', time_attr="year", stat="bogus")


@pytest.mark.parametrize("sort", sorted(stats.CPN_STATS))
def test_every_measure_in_every_collocation_view(random_corpus, sort):
    c = random_corpus
    for expected in ("ske", "span"):
        g = c.collocations_by_group('[lemma="fear"]', attr="lemma", group_attr="speaker", sort=sort,
                                    min_fab=1, min_fb=1, expected=expected)
        json.dumps(g, allow_nan=False)
        assert g["rows"] and g["sort"] == sort
        f = c.fluctuation('[lemma="fear"]', time_attr="year", stat=sort, min_fab=1, min_node=1, expected=expected)
        json.dumps(f, allow_nan=False)
