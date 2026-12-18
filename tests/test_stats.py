# SPDX-License-Identifier: GPL-3.0-or-later
"""app/stats.py against independent computations (scipy, brute force, closed forms) and published values."""
import math

import numpy as np
import pytest
from scipy import stats as st

from app import stats

approx = pytest.approx


# --------------------------------------------------------------------------- keywords
def test_keyness_log_likelihood_is_full_g2():
    # Dunning (1993): G² over the four cells of the 2×2 table (item / other items × focus / reference)
    a, b, c, d = 150, 40, 1_000_000, 2_000_000
    table = np.array([[a, b], [c - a, d - b]])
    g2 = st.chi2_contingency(table, correction=False, lambda_="log-likelihood")[0]
    r = stats.keyness([a], [b], c, d)
    assert r["ll"][0] == approx(g2, rel=1e-9)
    assert r["p"][0] == approx(st.chi2.sf(g2, 1))
    # differs from the two-cell shortcut of Rayson & Garside (2000)
    e1, e2 = c * (a + b) / (c + d), d * (a + b) / (c + d)
    two_cell = 2 * (a * math.log(a / e1) + b * math.log(b / e2))
    assert r["ll"][0] != approx(two_cell, rel=1e-9)
    neg = stats.keyness([b], [a], c, d)          # under-use is signed negative
    assert neg["ll"][0] < 0
    zero = stats.keyness([0], [12], 500, 1000)   # zero cells are handled (0 ln 0 = 0)
    assert np.isfinite(zero["ll"][0]) and zero["ll"][0] < 0


def test_keyness_effect_sizes():
    r = stats.keyness([100, 0], [50, 10], 1e6, 2e6, sm_n=1.0)
    assert r["log_ratio"][0] == approx(math.log2((100 / 1e6) / (50 / 2e6)))          # Hardie (2014)
    assert r["log_ratio"][1] == approx(math.log2((0.5 / 1e6) / (10 / 2e6)))          # zero -> 0.5
    assert r["pct_diff"][0] == approx((100 - 25) * 100 / 25)                         # Gabrielatos & Marchi (2012)
    assert r["simple_maths"][0] == approx((100 + 1) / (25 + 1))                      # Kilgarriff (2009)
    assert r["bic"][0] == approx(r["ll"][0] - math.log(3e6))                         # Wilson (2013)


# --------------------------------------------------------------------------- collocations
def test_association_measures():
    f_ab, f_a, f_b, n = 30, 200, 500, 1_000_000
    r = stats.association([f_ab], f_a, [f_b], n)
    assert r["logdice"][0] == approx(14 + math.log2(2 * f_ab / (f_a + f_b)))
    assert r["mi"][0] == approx(math.log2(f_ab * n / (f_a * f_b)))
    assert r["mi3"][0] == approx(math.log2(f_ab ** 3 * n / (f_a * f_b)))
    assert r["t"][0] == approx((f_ab - f_a * f_b / n) / math.sqrt(f_ab))
    # collocation LL is the full G² of the 2×2 contingency table
    table = np.array([[f_ab, f_a - f_ab], [f_b - f_ab, n - f_a - f_b + f_ab]])
    g2 = st.chi2_contingency(table, correction=False, lambda_="log-likelihood")[0]
    assert r["ll"][0] == approx(g2, rel=1e-6)


def test_association_ll_undefined_when_the_table_has_a_negative_cell():
    # f_AB counts window positions: it can exceed f_A (collocate twice around one node) or f_B
    # (one collocate token in the windows of two nodes). G² of such a "table" is not defined.
    r = stats.association([12, 30, 5], 10, [40, 20, 5], 1000)
    assert np.isnan(r["ll"][0]) and np.isnan(r["ll"][1])       # f_AB > f_A; f_AB > f_A and > f_B
    assert np.isfinite(r["ll"][2])                               # f_AB = f_B: boundary, still a valid table
    assert np.isfinite(r["mi"]).all() and np.isfinite(r["logdice"]).all()


# --------------------------------------------------------------------------- frequency
def test_goodness_of_fit_matches_scipy():
    obs, sizes = [30, 10, 25], [1000, 800, 1200]
    r = stats.goodness_of_fit(obs, sizes)
    exp = np.array(sizes) / sum(sizes) * sum(obs)
    x2, p = st.chisquare(obs, exp)
    g, gp = st.power_divergence(obs, exp, lambda_="log-likelihood")
    assert (r["chi2"], r["chi2_p"], r["g"], r["g_p"]) == (approx(x2), approx(p), approx(g), approx(gp))
    assert r["cohen_w"] == approx(math.sqrt(x2 / sum(obs)))
    assert r["df"] == 2


def test_dispersion_dp():
    # Hand computation from the definition (Gries 2008): parts of 9, 10, 10, 10, 11 words, item frequencies 1..5:
    # DP = 0.5 Σ|v_i/f − s_i| = 0.18; DPnorm = DP / (1 − min s) (Lijffijt & Gries 2012) = 0.18 / 0.82
    r = stats.dispersion([1, 2, 3, 4, 5], [9, 10, 10, 10, 11])
    assert r["dp"] == approx(0.18)
    assert r["dp_norm"] == approx(0.18 / 0.82)
    assert r["range"] == 5
    even = stats.dispersion([10, 20, 30], [100, 200, 300])
    assert even["dp"] == approx(0.0, abs=1e-12)


def test_arf_against_definition():
    rng = np.random.default_rng(3)
    N = 1000
    pos = np.sort(rng.choice(N, 40, replace=False))
    gid = rng.integers(0, 3, 40)
    g, f, arf = stats.arf_grouped(gid, pos, N)
    for item, ff, a in zip(g, f, arf):
        p = pos[gid == item]
        v = N / len(p)
        d = np.diff(p).tolist()
        d.insert(0, p[0] + N - p[-1])               # circular distance for the first occurrence
        assert a == approx(sum(min(x, v) for x in d) / v)
        assert ff == len(p)
    # evenly spread occurrences: ARF = f; all adjacent: ARF -> about 1
    _, _, a_even = stats.arf_grouped(np.zeros(10, int), np.arange(0, 1000, 100), 1000)
    assert a_even[0] == approx(10)
    _, _, a_clump = stats.arf_grouped(np.zeros(10, int), np.arange(10), 1000)
    assert a_clump[0] < 1.2


# --------------------------------------------------------------------------- groups
def test_text_level_pair():
    a = [5.0, 6, 7, 8, 9]
    b = [1.0, 2, 3, 4]
    r = stats.text_level_pair(a, b)
    u, p = st.mannwhitneyu(a, b, alternative="two-sided")
    assert (r["mw_u"], r["mw_p"]) == (approx(u), approx(p))
    assert r["r_rb"] == approx(1.0)                                   # every a > every b (Kerby 2014)
    t, tp = st.ttest_ind(a, b, equal_var=False)
    assert (r["welch_t"], r["welch_p"]) == (approx(t), approx(tp))
    sp = math.sqrt((4 * np.var(a, ddof=1) + 3 * np.var(b, ddof=1)) / 7)
    assert r["cohen_d"] == approx((np.mean(a) - np.mean(b)) / sp)


def test_kruskal_epsilon_squared():
    g = [[1, 2, 3, 4], [3, 5, 6], [7, 8, 9, 10, 11]]
    r = stats.kruskal(g)
    h, p = st.kruskal(*g)
    assert (r["h"], r["p"], r["df"]) == (approx(h), approx(p), 2)
    assert r["epsilon2"] == approx(h / (12 - 1))                     # Tomczak & Tomczak (2014)


def test_log_ratio_ci():
    lr, lo, hi = stats.log_ratio_ci(40, 10, 1e6, 1e6)
    assert lr == approx(2.0)
    se = math.sqrt(1 / 40 + 1 / 10) / math.log(2)
    assert (lo, hi) == (approx(2 - 1.959964 * se), approx(2 + 1.959964 * se))


def test_bootstrap_pair_symmetry():
    rng = np.random.default_rng(0)
    ra, rb = rng.normal(1.0, 0.1, 2000), rng.normal(1.0, 0.1, 2000)
    assert stats.bootstrap_pair(ra, rb)["boot_p"] > 0.05
    assert stats.bootstrap_pair(ra + 1, rb)["boot_p"] < 0.01
    assert stats.bootstrap_pair(ra, rb)["boot_p"] == approx(stats.bootstrap_pair(rb, ra)["boot_p"])


def test_bootstrap_pair_follows_lijffijt_et_al_2016():
    # Lijffijt et al. (2016: eqs 5-7): P = mean H(r_A - r_B), H = 1 / 0.5 / 0 (mid-P);
    # p = 2 min(P, 1 - P); reported p* = (p N + 1) / (N + 1)
    ra = np.array([5, 5, 5, 5, 5, 5, 5, 5, 2, 1.0])
    rb = np.array([1, 1, 1, 1, 1, 1, 1, 1, 2, 3.0])           # 8 greater, 1 tie, 1 smaller
    P = (8 + 0.5) / 10
    assert stats.bootstrap_pair(ra, rb)["boot_p"] == approx((2 * min(P, 1 - P) * 10 + 1) / 11)
    assert stats.bootstrap_pair(ra[:8], rb[:8])["boot_p"] == approx(1 / 9)    # smallest possible value
    same = np.ones(50)
    assert stats.bootstrap_pair(same, same)["boot_p"] == approx(1.0)         # all ties: P = 0.5


def test_bootstrap_pair_ci_with_zero_frequencies():
    ra = np.full(100, 2.0)
    rb = np.r_[np.zeros(10), np.full(90, 1.0)]                 # 10% of the replicates have no hit in B
    r = stats.bootstrap_pair(ra, rb)
    assert r["boot_lr_lo"] == approx(1.0)
    assert r["boot_lr_hi"] is None                              # upper bound: +infinity
    assert stats.bootstrap_pair(np.zeros(20), np.zeros(20))["boot_lr_lo"] is None


# --------------------------------------------------------------------------- time
def test_lowess_reproduces_a_line_and_resists_an_outlier():
    x = np.arange(20.0)
    y = 3 * x + 2
    assert stats.lowess(x, y) == approx(y)
    y2 = y.copy()
    y2[10] += 100
    fit = stats.lowess(x, y2)
    assert abs(fit[9] - y[9]) < 1.0                                 # robustness iterations (Cleveland 1979)


def test_lowess_matches_statsmodels():
    # Reference values from statsmodels 0.14 (nonparametric.lowess, frac = 0.5, delta = 0), an independent
    # implementation of Cleveland (1979). Here the window holds frac·n = 10 points in both programs.
    x = np.arange(20.0)
    y = np.array([3.1, 2.4, 4.0, 3.6, 5.2, 4.9, 6.3, 5.8, 7.5, 7.1, 15.0, 8.4, 9.6, 9.1, 10.7, 10.2, 11.9, 11.3, 12.8, 12.6])
    no_rob = [2.591912, 3.112657, 3.634466, 4.156464, 4.68629, 5.26552, 5.96407, 6.95163, 7.892787, 8.63721,
              9.209276, 9.730874, 10.079956, 10.239075, 10.346991, 10.749547, 11.277101, 11.802167, 12.325838, 12.849377]
    rob2 = [2.61107, 3.128681, 3.647582, 4.166929, 4.694014, 5.270915, 5.827624, 6.36576, 6.896513, 7.459101,
            8.001219, 8.551679, 9.085969, 9.658358, 10.209976, 10.751139, 11.27634, 11.798911, 12.32013, 12.841313]
    assert stats.lowess(x, y, 0.5, iters=0) == approx(no_rob, abs=1e-4)
    assert stats.lowess(x, y, 0.5, iters=2) == approx(rob2, abs=1e-4)


def test_trend_and_spearman_constant_series():
    # tau and rho are undefined for a constant series: None (JSON has no NaN), not an exception
    x = np.arange(6.0)
    r = stats.trend(x, np.zeros(6))
    assert r["tau"] is None and r["slope"] == 0.0
    assert stats.spearman(x, np.ones(6))["rho"] is None


def test_trend_and_spearman_match_scipy():
    x = np.arange(10.0)
    y = np.array([1, 3, 2, 5, 4, 6, 8, 7, 9, 12.0])
    r = stats.trend(x, y)
    tau, p = st.kendalltau(x, y)
    slope = st.theilslopes(y, x)[0]
    assert (r["tau"], r["tau_p"], r["slope"]) == (approx(tau), approx(p), approx(slope))
    rho, rp = st.spearmanr(x, y)
    s = stats.spearman(x, y)
    assert (s["rho"], s["p"]) == (approx(rho), approx(rp))


# --------------------------------------------------------------------------- lexical diversity
def test_uber():
    # U = (log10 N)² / (log10 N − log10 V)
    assert stats.uber([1000], [500])[0] == approx(9 / (3 - math.log10(500)))
    assert np.isnan(stats.uber([100], [100])[0])                     # V = N: undefined


# --------------------------------------------------------------------------- coding
def test_wilson_interval():
    lo, hi = stats.wilson(5, 10)
    assert (float(lo), float(hi)) == (approx(0.2366, abs=1e-4), approx(0.7634, abs=1e-4))
    # Newcombe (1998): worked examples for the score interval without continuity correction
    for k, n, l, h in [(81, 263, 0.2553, 0.3662), (15, 148, 0.0624, 0.1605), (0, 20, 0.0, 0.1611), (1, 29, 0.0061, 0.1718)]:
        lo, hi = stats.wilson(k, n)
        assert (float(lo), float(hi)) == (approx(l, abs=5e-5), approx(h, abs=5e-5))


def test_crosstab_matches_scipy():
    rng = np.random.default_rng(1)
    x = rng.integers(0, 3, 300)
    y = (x + (rng.random(300) < 0.4) * rng.integers(0, 3, 300)) % 3
    r = stats.crosstab(x, y, 3, 3, n_sim=2000)
    t = np.array(r["table"])
    chi2, p, df, e = st.chi2_contingency(t, correction=False)
    assert (r["chi2"], r["p"], r["df"]) == (approx(chi2), approx(p), df)
    assert r["cramers_v"] == approx(math.sqrt(chi2 / (t.sum() * 2)))
    # adjusted residuals (Agresti 2013)
    n, rs, cs = t.sum(), t.sum(1, keepdims=True), t.sum(0, keepdims=True)
    adj = (t - e) / np.sqrt(e * (1 - rs / n) * (1 - cs / n))
    assert np.array(r["adj_residuals"]) == approx(adj)
    assert 0 < r["p_sim"] <= 1


def test_crosstab_fisher_2x2():
    x = np.array([0] * 10 + [1] * 10)
    y = np.array([0] * 8 + [1] * 2 + [0] * 3 + [1] * 7)
    r = stats.crosstab(x, y, 2, 2, n_sim=0)
    odds, p = st.fisher_exact([[8, 2], [3, 7]])
    assert (r["fisher_p"], r["odds_ratio"]) == (approx(p), approx(odds))


def test_cochran_armitage_equals_n_r_squared():
    # Without the N/(N−1) factor, the Cochran-Armitage z² equals N·r², r = Pearson correlation
    # between the score of each observation and its binary outcome.
    k, n, s = np.array([5, 10, 18, 25]), np.array([50, 50, 50, 50]), np.array([0, 1, 2, 3])
    score = np.repeat(s, n)
    outcome = np.concatenate([[1] * kk + [0] * (nn - kk) for kk, nn in zip(k, n)])
    r = np.corrcoef(score, outcome)[0, 1]
    res = stats.cochran_armitage(k, n, s)
    assert res["z"] ** 2 == approx(n.sum() * r ** 2)
    assert res["z"] > 0


def test_cochran_armitage_malformation_data():
    # Graubard & Korn (1987): malformation by maternal alcohol consumption (0, <1, 1-2, 3-5, >=6 drinks a day),
    # midpoint scores 0, 0.5, 1.5, 4, 7. Agresti (2013) reports the linear-trend statistic M² = (N-1) r² = 6.57.
    k = np.array([48, 38, 5, 1, 1])
    n = np.array([17066, 14464, 788, 126, 37]) + k
    res = stats.cochran_armitage(k, n, [0, 0.5, 1.5, 4.0, 7.0])
    assert res["z"] ** 2 * (n.sum() - 1) / n.sum() == approx(6.57, abs=5e-3)
    assert res["p"] == approx(2 * st.norm.sf(res["z"]))


def test_agreement_krippendorff_binary_example():
    # Krippendorff, K. (2011). Computing Krippendorff's alpha-reliability. Departmental Papers (ASC) 43,
    # University of Pennsylvania: two observers, ten units, binary data -> alpha = 0.095.
    a = np.array([0, 1, 0, 0, 0, 0, 0, 0, 1, 0])
    b = np.array([1, 1, 1, 0, 0, 1, 0, 0, 0, 0])
    r = stats.agreement(a, b, 2, n_boot=0)
    assert r["alpha"] == approx(0.095, abs=5e-4)
    # Cohen's kappa by hand: po = 0.6; pe = 0.8·0.6 + 0.2·0.4 = 0.56 -> (0.6 − 0.56) / 0.44
    assert r["agreement"] == approx(0.6)
    assert r["kappa"] == approx(0.04 / 0.44)


def test_agreement_alpha_matches_coincidence_matrix():
    rng = np.random.default_rng(7)
    a = rng.integers(0, 4, 200)
    b = np.where(rng.random(200) < 0.6, a, rng.integers(0, 4, 200))
    # nominal alpha from the coincidence matrix (Krippendorff 2004, ch. 11)
    o = np.zeros((4, 4))
    for x, y in zip(a, b):
        o[x, y] += 1
        o[y, x] += 1
    nc, n = o.sum(1), o.sum()
    do = n - np.trace(o)
    de = (n * n - (nc ** 2).sum()) / (n - 1)
    r = stats.agreement(a, b, 4, n_boot=200)
    assert r["alpha"] == approx(1 - do / de)
    assert r["alpha_ci"][0] < r["alpha"] < r["alpha_ci"][1]


def test_association_span_is_the_contingency_table_of_evert_2008():
    # sample of n tokens (node tokens excluded); r1 tokens in the node's spans; c1 collocate tokens; o11 inside
    o11, r1, c1, n, f_a, f_b = 12, 300, 50, 10_000, 30, 60
    r = stats.association_span([o11], r1, [c1], n, f_a, [f_b])
    table = np.array([[o11, r1 - o11], [c1 - o11, n - r1 - c1 + o11]])
    g2 = st.chi2_contingency(table, correction=False, lambda_="log-likelihood")[0]
    e11 = r1 * c1 / n
    assert r["ll"][0] == approx(g2, rel=1e-9)
    assert r["mi"][0] == approx(math.log2(o11 / e11))           # = 3 here
    assert r["mi3"][0] == approx(math.log2(o11 ** 3 / e11))
    assert r["t"][0] == approx((o11 - e11) / math.sqrt(o11))
    assert r["logdice"][0] == approx(14 + math.log2(2 * o11 / (f_a + f_b)))   # Rychlý (2008), unchanged


def test_poisson_ci_garwood():
    """Garwood (1936): the bounds L, U of k solve P(X >= k; L) = P(X <= k; U) = 0.025."""
    assert stats.poisson_ci(0) == (0.0, pytest.approx(3.6888794541139363))
    lo, hi = stats.poisson_ci(1)
    assert lo == pytest.approx(0.0253178, abs=1e-6) and hi == pytest.approx(5.5716434, abs=1e-6)
    for k in (1, 3, 10, 40):
        lo, hi = stats.poisson_ci(k)
        assert st.poisson.sf(k - 1, lo) == pytest.approx(0.025)
        assert st.poisson.cdf(k, hi) == pytest.approx(0.025)
