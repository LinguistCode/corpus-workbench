# SPDX-License-Identifier: GPL-3.0-or-later
"""The relative-frequency base (per million, per 100,000, per 10,000) is a display setting: the server
computes and returns frequencies per million, and the interface divides them by 10^6 / base
(app.js: rf). That is only correct if every statistic the server derives from relative frequencies
is either invariant or equivariant under y -> c*y (c > 0): then the per-million result divided by
10^6 / base is exactly what the same computation gives on frequencies in the other base. These
tests check it for each such statistic with c = 1/10 and 1/100, on the functions the analyses use,
and on the analyses themselves. Simple maths (Kilgarriff 2009) is the one score that is not
scale-invariant, which is why it is always computed per million."""
import numpy as np
import pytest

from app import stats

C = [0.1, 0.01]            # per 100,000 and per 10,000, from per million
RTOL = 1e-12


def rel(rng, n):
    """per-million relative frequencies of n texts, with zeros and ties"""
    h = rng.poisson(3, n).astype(float)
    z = rng.integers(500, 5000, n).astype(float)
    return h / z * 1e6


@pytest.mark.parametrize("c", C)
def test_rank_and_standardised_tests_are_invariant(c):
    rng = np.random.default_rng(1)
    a, b = rel(rng, 40), rel(rng, 33)
    p1, p2 = stats.text_level_pair(a, b), stats.text_level_pair(a * c, b * c)
    for k in ("mw_u", "mw_p", "r_rb"):
        assert p2[k] == p1[k]                       # ranks: identical
    for k in ("welch_t", "welch_p", "cohen_d"):
        assert p2[k] == pytest.approx(p1[k], rel=RTOL)
    k1, k2 = stats.kruskal([a, b, a[:10]]), stats.kruskal([a * c, b * c, a[:10] * c])
    assert k2 == k1
    t = np.arange(len(a), dtype=float)
    assert stats.spearman(t, a * c) == stats.spearman(t, a)


@pytest.mark.parametrize("c", C)
def test_descriptives_scale(c):
    rng = np.random.default_rng(2)
    a = rel(rng, 57)
    d1, d2 = stats.describe(a), stats.describe(a * c)
    for k, v in d1.items():
        if k in ("n", "outliers"):
            assert d2[k] == v
        else:
            assert d2[k] == pytest.approx(v * c, rel=RTOL, abs=1e-300)


@pytest.mark.parametrize("c", C)
def test_trend_and_lowess_scale(c):
    rng = np.random.default_rng(3)
    for n in (5, 12, 30):                            # n < 10: no robustness iterations
        x = np.arange(2000, 2000 + n, dtype=float)
        y = rel(rng, n) + np.linspace(0, 500, n)
        y[n // 2] *= 6                               # an outlier, so the robustness weights matter
        assert stats.lowess(x, y * c) == pytest.approx(stats.lowess(x, y) * c, rel=1e-10)
        t1, t2 = stats.trend(x, y), stats.trend(x, y * c)
        assert t2["tau"] == t1["tau"] and t2["tau_p"] == t1["tau_p"]
        for k in ("slope", "slope_lo", "slope_hi", "intercept"):
            assert t2[k] == pytest.approx(t1[k] * c, rel=1e-10, abs=1e-12)


@pytest.mark.parametrize("c", C)
def test_bootstrap_scales_and_its_tests_are_invariant(c):
    h = np.array([0, 3, 5, 1, 2, 8, 0, 4], float)
    z = np.array([900, 1500, 2100, 800, 1200, 3000, 700, 1600], float)
    r1 = stats.bootstrap_rel(h, z, 999, np.random.default_rng(4)) * 1e6
    r2 = stats.bootstrap_rel(h, z, 999, np.random.default_rng(4)) * 1e6 * c
    assert np.percentile(r2, [2.5, 97.5]) == pytest.approx(np.percentile(r1, [2.5, 97.5]) * c, rel=RTOL)
    rb = stats.bootstrap_rel(h[::-1] + 1, z, 999, np.random.default_rng(5)) * 1e6
    b1, b2 = stats.bootstrap_pair(r1, rb), stats.bootstrap_pair(r2, rb * c)
    assert b2["boot_p"] == b1["boot_p"]
    assert b2["boot_lr_lo"] == pytest.approx(b1["boot_lr_lo"], rel=RTOL)
    assert b2["boot_lr_hi"] == pytest.approx(b1["boot_lr_hi"], rel=RTOL)


@pytest.mark.parametrize("c", C)
def test_keyness_ratios_invariant_but_simple_maths_is_not(c):
    a, b = np.array([12, 0, 300, 5.0]), np.array([3, 7, 250, 0.0])
    cs, ds = 120_000, 450_000
    k = stats.keyness(a, b, cs, ds)
    pa, pb = a / cs * 1e6, b / ds * 1e6
    assert k["pmw_focus"] == pytest.approx(pa, rel=RTOL) and k["pmw_ref"] == pytest.approx(pb, rel=RTOL)
    # %DIFF and Log Ratio are ratios of relative frequencies: the base cancels out
    nz = pb > 0
    assert ((pa * c - pb * c) * 100)[nz] / (pb * c)[nz] == pytest.approx(k["pct_diff"][nz], rel=1e-10)
    assert (np.log2(np.maximum(a, 0.5) / cs * 1e6 * c) - np.log2(np.maximum(b, 0.5) / ds * 1e6 * c)) == \
        pytest.approx(k["log_ratio"], rel=1e-10)
    # simple maths: (f1 + N) / (f2 + N) depends on the base when N > 0, so it is defined per million
    assert k["simple_maths"] == pytest.approx((pa + 1) / (pb + 1), rel=RTOL)
    assert not np.allclose((pa * c + 1) / (pb * c + 1), k["simple_maths"])


def test_analyses_return_per_million(random_corpus):
    """The interface divides these fields by 10^6 / base: they must be per million."""
    c = random_corpus
    q = '[lemma="fear"]'
    s, _ = c.hits(q, None, "word")
    n = int(c.udoc("tokens").sum())
    assert c.kwic(q, None, "word", page=1, page_size=5)["pm"] == pytest.approx(len(s) / n * 1e6, rel=RTOL)
    cmp = c.compare(q, group_attr="speaker", n_boot=0)
    for g in cmp["groups"]:
        assert g["pm"] == pytest.approx(g["hits"] / g["size"] * 1e6, rel=RTOL)
    t = c.over_time(q, n_boot=200)
    for r in t["rows"]:
        assert r["pm"] == pytest.approx(r["hits"] / r["size"] * 1e6, rel=RTOL)
    # the LOWESS trend and the Theil-Sen slope, recomputed on per-10,000 frequencies, are the
    # per-million values divided by 100
    x = np.array([r["key"] for r in t["rows"]])
    y = np.array([r["pm"] for r in t["rows"]]) / 100
    assert stats.lowess(x, y, t["frac"]) == pytest.approx(np.array([r["lowess"] for r in t["rows"]]) / 100, rel=1e-10)
    assert stats.trend(x, y)["slope"] == pytest.approx(t["trend"]["slope"] / 100, rel=1e-10)
