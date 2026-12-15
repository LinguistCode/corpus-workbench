"""app/sampling.py (Cochran's sample size) against closed forms, published tables and exact
hypergeometric coverage; and the Cochran option of the concordance sample and coding projects."""
import math

import numpy as np
import pytest
from scipy import stats as st

from app import sampling

approx = pytest.approx


# --------------------------------------------------------------------------- formula
def test_n0_closed_form():
    r = sampling.cochran(10**9, fpc=False)
    z = st.norm.ppf(0.975)
    assert r["z"] == approx(1.959963984540054)
    assert r["n0"] == approx(z * z * 0.25 / 0.0025)          # 384.146 (Cochran 1977, ch. 4)
    assert r["n"] == 385
    r = sampling.cochran(10**9, confidence=0.99, margin=0.03, p=0.2, fpc=False)
    z = st.norm.ppf(0.995)
    assert r["n0"] == approx(z * z * 0.16 / 0.0009)
    assert r["n"] == math.ceil(z * z * 0.16 / 0.0009)


def test_fpc_is_the_exact_solution_of_the_srswor_variance():
    # z² (N-n)/(N-1) P(1-P)/n = d²  <=>  n = n0 / (1 + (n0-1)/N)
    for N in (37, 400, 2500, 10**6):
        r = sampling.cochran(N, 0.9, 0.04, 0.3)
        n = r["n_exact"]
        assert r["z"] ** 2 * (N - n) / (N - 1) * 0.21 / n == approx(0.04 ** 2, rel=1e-10)


@pytest.mark.parametrize("N,km", [(10, 10), (20, 19), (50, 44), (100, 80), (200, 132), (500, 217),
                                  (1000, 278), (2000, 322), (5000, 357), (10000, 370), (20000, 377),
                                  (50000, 381)])
def test_krejcie_morgan_table(N, km):
    # Krejcie & Morgan (1970, Table 1): same formula with chi²(1, .95) = 3.841, rounded to the nearest
    # integer; we round up, so the unrounded value must round to their entry
    r = sampling.cochran(N)
    assert round(r["n_exact"]) == km
    assert r["n"] == math.ceil(r["n_exact"] - 1e-9)


def test_rounding_up_gives_the_smallest_sufficient_n():
    rng = np.random.default_rng(0)
    for _ in range(300):
        N = int(rng.integers(2, 200_000))
        conf = float(rng.choice([0.8, 0.9, 0.95, 0.99]))
        d = float(rng.uniform(0.01, 0.2))
        p = float(rng.uniform(0.05, 0.95))
        r = sampling.cochran(N, conf, d, p)
        n = r["n"]
        assert 1 <= n <= N
        assert r["achieved_margin"] <= d + 1e-12
        if 1 < n < N:   # one line fewer misses the target
            assert sampling.margin_of_error(n - 1, N, conf, p) > d


def test_monotonicity_and_edge_cases():
    ns = [sampling.cochran(N)["n"] for N in (1, 2, 5, 50, 500, 5000, 50000, 500000)]
    assert ns == sorted(ns) and ns[0] == 1 and ns[-1] <= 385
    assert sampling.cochran(0)["n"] == 0 and sampling.cochran(0)["achieved_margin"] is None
    assert sampling.cochran(10)["n"] == 10                  # small populations: take every hit
    assert sampling.cochran(1)["achieved_margin"] == 0.0     # the whole population: no sampling error
    # p(1-p) is largest at .5
    assert sampling.cochran(10**6, p=0.5)["n"] > sampling.cochran(10**6, p=0.2)["n"] == \
        sampling.cochran(10**6, p=0.8)["n"]


def test_design_effect_and_no_fpc():
    a = sampling.cochran(5000, deff=1.0)
    b = sampling.cochran(5000, deff=2.5)
    assert b["n0"] == approx(2.5 * a["n0"])
    assert b["n_exact"] == approx(b["n0"] / (1 + (b["n0"] - 1) / 5000))
    c = sampling.cochran(5000, deff=2.5, fpc=False)
    assert c["n"] == math.ceil(c["n0"])
    small = sampling.cochran(100, fpc=False)
    assert small["n"] == 100 and not small["enough_hits"]   # never more than N, flagged
    assert c["enough_hits"] and all(sampling.cochran(N)["enough_hits"] for N in (1, 7, 300, 10**5))
    assert sampling.margin_of_error(400, 5000, deff=2.5, fpc=False) == approx(
        st.norm.ppf(0.975) * math.sqrt(2.5 * 0.25 / 400))


@pytest.mark.parametrize("N,P,conf,d", [(2000, 0.3, 0.95, 0.05), (500, 0.5, 0.95, 0.05),
                                        (10000, 0.5, 0.99, 0.03), (5000, 0.1, 0.95, 0.02)])
def test_exact_coverage_is_close_to_nominal(N, P, conf, d):
    # P(|p̂ - P| <= d) for an SRSWOR of n hits, from the hypergeometric distribution: the
    # normal approximation behind Cochran's n is accurate to about a point here
    n = sampling.cochran(N, conf, d, P)["n"]
    K = round(N * P)
    x = np.arange(n + 1)
    cov = st.hypergeom.pmf(x, N, K, n)[np.abs(x / n - K / N) <= d + 1e-12].sum()
    assert cov >= conf - 0.015


@pytest.mark.parametrize("kw", [dict(confidence=1), dict(confidence=0), dict(margin=0), dict(margin=1.2),
                                dict(p=0), dict(p=1), dict(deff=0.5), dict(deff=float("inf"))])
def test_invalid_parameters(kw):
    with pytest.raises(ValueError):
        sampling.cochran(1000, **kw)


def test_from_request():
    assert sampling.from_request(None, 100) is None
    assert sampling.from_request({}, 100000) == sampling.cochran(100000)
    r = sampling.from_request({"margin": 0.1, "p": None}, 1000)
    assert r["margin"] == 0.1 and r["p"] == 0.5 and r["confidence"] == 0.95
    with pytest.raises(ValueError):
        sampling.from_request({"margn": 0.1}, 1000)


# --------------------------------------------------------------------------- corpus
def test_concordance_cochran_sample(random_corpus):
    c = random_corpus
    s, _ = c.hits('[lc="the"]')
    N = len(s)
    smp = {"seed": 7, "cochran": {"margin": 0.1}}
    k = c.kwic('[lc="the"]', sample=smp, page_size=500)
    want = sampling.cochran(N, margin=0.1)["n"]
    assert k["total"] == want == k["sample"]["n"] == k["sample"]["drawn"]
    assert k["sample"]["cochran"]["N"] == N == k["all_hits"]
    # same seed, same lines; a fixed n with the same seed gives the same lines too
    again = c.kwic('[lc="the"]', sample=smp, page_size=500)
    fixed = c.kwic('[lc="the"]', sample={"seed": 7, "n": want}, page_size=500)
    ids = lambda r: [ln["start"] for ln in r["lines"]]
    assert ids(k) == ids(again) == ids(fixed)
    # a narrower margin keeps every line of the wider one (prefix of the same seeded order)
    big = c.kwic('[lc="the"]', sample={"seed": 7, "cochran": {"margin": 0.05}}, page_size=500)
    assert set(ids(k)) <= set(ids(big))
    info, rows = c.kwic_all('[lc="the"]', sample=smp)
    assert info["n"] == want and len(list(rows)) == want


def test_concordance_cochran_with_cap_per_document(random_corpus):
    c = random_corpus
    k = c.kwic('[lc="the"]', sample={"seed": 3, "per_doc": 1, "cochran": {}})
    smp = k["sample"]
    assert smp["drawn"] == min(smp["n"], smp["eligible"]) and smp["eligible"] <= smp["N"]
    assert k["docs_with_hits"] == k["total"]          # at most one line per document


def test_sample_size_method(random_corpus):
    r = random_corpus.sample_size('[lc="the"]', cochran={"confidence": 0.99})
    assert r["n"] == sampling.cochran(r["N"], 0.99)["n"] and r["eligible"] == r["N"]
    with pytest.raises(ValueError):
        random_corpus.kwic('[lc="the"]', sample={"seed": 1, "cochran": {"margin": 0}})
