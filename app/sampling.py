# SPDX-License-Identifier: GPL-3.0-or-later
"""
Sample size for estimating a proportion among the hits of a query (Cochran 1977).

The concordance and coding projects draw a simple random sample without replacement
(SRSWOR) of the hits with a seeded numpy Generator (Corpus.sample_order). This module only
decides how many lines to draw.

Model. The population is the N hits of the query (after any context filter). Each hit has a
category (e.g. a sense); P is the proportion of hits in a given category. With an SRSWOR of
size n, the sample proportion p is unbiased for P and

    V(p) = (N - n) / (N - 1) * P(1 - P) / n                      (Cochran 1977, ch. 3)

Asking that |p - P| <= d with probability 1 - alpha under the normal approximation,
i.e. z * sqrt(V(p)) = d with z = Phi^-1(1 - alpha/2), and solving for n gives

    n0 = z^2 P(1 - P) / d^2
    n  = n0 / (1 + (n0 - 1) / N)                                 (Cochran 1977, ch. 4)

which is rounded up so that the requested precision is reached. P(1 - P) is largest at
P = .5, the conservative default when nothing is known about P. The formula holds for one
proportion at a time: the precision applies to each category separately, not to all
categories of a scheme simultaneously (for that, see Thompson 1987).

Population of inference. With the finite population correction (fpc=True), the target is
the proportion among the N hits of this corpus. SRSWOR of hits is then a valid design even
though hits cluster in documents: the variance above is exact for this target and no
design effect is needed. If the aim is to generalise beyond the corpus (the texts taken as
a sample from a larger population of texts), the corpus itself is a cluster sample of
texts; hits from one text are correlated, so the effective sample size is smaller. In that
case set fpc=False (the population is no longer the N hits) and give a design effect
deff = 1 + (m - 1) * rho (Kish 1965), with m the mean number of sampled lines per text and
rho the intra-text correlation of the category, both of which must be guessed in advance.
n0 is then multiplied by deff.

References
- Cochran, W. G. (1977). Sampling Techniques, 3rd ed. New York: Wiley.
- Kish, L. (1965). Survey Sampling. New York: Wiley.
- Krejcie, R. V. & Morgan, D. W. (1970). Determining sample size for research activities.
  Educational and Psychological Measurement 30(3), 607-610.
- Thompson, S. K. (1987). Sample size for estimating multinomial proportions.
  The American Statistician 41(1), 42-46.
"""
from __future__ import annotations

import math

from scipy.stats import norm

DEFAULTS = {"confidence": 0.95, "margin": 0.05, "p": 0.5, "deff": 1.0, "fpc": True}


def z_value(confidence: float) -> float:
    """Two-sided standard normal quantile: Phi^-1(1 - (1 - confidence) / 2)."""
    return float(norm.ppf(0.5 + confidence / 2))


def _params(confidence, margin, p, deff):
    confidence, margin, p, deff = float(confidence), float(margin), float(p), float(deff)
    if not 0 < confidence < 1:
        raise ValueError("The confidence level must be between 0 and 1 (e.g. 0.95)")
    if not 0 < margin < 1:
        raise ValueError("The margin of error must be between 0 and 1 (e.g. 0.05 for ±5 points)")
    if not 0 < p < 1:
        raise ValueError("The expected proportion must be strictly between 0 and 1 (0.5 if unknown)")
    if not (deff >= 1 and math.isfinite(deff)):
        raise ValueError("The design effect must be 1 or more")
    return confidence, margin, p, deff


def cochran(N: int, confidence: float = 0.95, margin: float = 0.05, p: float = 0.5,
            deff: float = 1.0, fpc: bool = True) -> dict:
    """Number of hits to sample so that a proportion is estimated within ±margin at the given
    confidence level (Cochran 1977, ch. 4), optionally inflated by a design effect.

    Returns the parameters, z, n0 (before the finite population correction, deff included),
    n_exact (after it, unrounded) and n (rounded up, at most N)."""
    confidence, margin, p, deff = _params(confidence, margin, p, deff)
    N = int(N)
    if N < 0:
        raise ValueError("N must be 0 or more")
    z = z_value(confidence)
    n0 = deff * z * z * p * (1 - p) / (margin * margin)
    if N == 0:
        n_exact = 0.0
    elif fpc:
        n_exact = n0 / (1 + (n0 - 1) / N)
    else:
        n_exact = n0
    # round up; the tolerance keeps an exact integer computed with rounding error (e.g. 96.00000000000001)
    n = min(N, max(1 if N else 0, math.ceil(n_exact - 1e-9)))
    # without the fpc, n0 can exceed the hits available: n is then N and the margin is not reached
    return {"N": N, "confidence": confidence, "margin": margin, "p": p, "deff": deff, "fpc": bool(fpc),
            "z": z, "n0": n0, "n_exact": n_exact, "n": int(n), "enough_hits": bool(N) and n_exact <= N,
            "achieved_margin": margin_of_error(n, N, confidence, p, deff, fpc) if n else None}


def margin_of_error(n: int, N: int, confidence: float = 0.95, p: float = 0.5, deff: float = 1.0,
                    fpc: bool = True) -> float:
    """Half-width z * sqrt(deff * p(1-p)/n * (N-n)/(N-1)) of the normal-approximation interval
    for a proportion estimated from an SRSWOR of n of N hits (the inverse of cochran())."""
    confidence, _, p, deff = _params(confidence, 0.5, p, deff)
    n, N = int(n), int(N)
    if n < 1 or (fpc and n > N):
        raise ValueError("Need 1 <= n <= N")
    f = (N - n) / (N - 1) if fpc and N > 1 else (0.0 if fpc else 1.0)
    return z_value(confidence) * math.sqrt(deff * p * (1 - p) / n * f)


def from_request(spec: dict | None, N: int) -> dict | None:
    """cochran() from an API dict {confidence, margin, p, deff, fpc}; missing keys take DEFAULTS
    ({} = all defaults). None = no Cochran sample size."""
    if spec is None:
        return None
    if not isinstance(spec, dict):
        raise ValueError("cochran must be an object {confidence, margin, p, deff, fpc}")
    unknown = set(spec) - set(DEFAULTS)
    if unknown:
        raise ValueError(f"Unknown Cochran parameter(s): {', '.join(sorted(unknown))}")
    a = {**DEFAULTS, **{k: v for k, v in spec.items() if v is not None}}
    return cochran(N, a["confidence"], a["margin"], a["p"], a["deff"], bool(a["fpc"]))
