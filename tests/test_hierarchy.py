"""Units of observation for text-level statistics when documents are nested (chapters in works
in authors): choice of the unit, pooled values checked by hand, identity with the document-level
results when no hierarchy is declared, and the type I error rate that motivates it."""
from __future__ import annotations

import numpy as np
import pytest
from scipy import stats as st

from corpus_factory import LIT_WORKS, literary_docs, write_index

from app import stats  # noqa: E402
from app.corpus import Corpus  # noqa: E402

Q = '[lemma="fear"]'


@pytest.fixture()
def lit(tmp_path):
    c = Corpus(write_index(tmp_path / "novels", literary_docs(), "Novels"))
    c.set_schema({"levels": ["author", "work"]})
    return c


def _per_work(c, authors=None):
    """Hits and sizes per work, by hand, in order of first appearance."""
    s, _ = c.hits(Q)
    hd = np.bincount(c.doc_id[s], minlength=c.n_docs)
    out = {}
    for i, d in enumerate(c.docs):
        if authors and d["author"] not in authors:
            continue
        h, z = out.get(d["work"], (0, 0))
        out[d["work"]] = (h + int(hd[i]), z + int(c.doc_len[i]))
    return out


# ----------------------------------------------------------------------------- choice of the unit
def test_auto_unit_is_outermost_nested_level(lit):
    r = lit.compare(Q, group_attr="author", n_boot=0)
    assert r["units"]["attr"] == "work" and r["units"]["mode"] == "auto"     # author is the grouping itself
    assert [g["units"] for g in r["groups"]] == [3, 3, 2]
    # grouping by publication year: one work per year here, so no level is finer than the groups
    r = lit.compare(Q, group_attr="year", n_boot=0)
    assert r["units"]["attr"] is None and not r["units"].get("note")
    # grouping by work: no level below the groups, documents are the units, no warning
    r = lit.compare(Q, group_attr="work", n_boot=0)
    assert r["units"]["attr"] is None and not r["units"].get("note")


def test_auto_unit_with_subcorpora(lit):
    a = lit.save_subcorpus("Hugo+Sand", {"author": ["Hugo", "Sand"]}, {})["id"]
    b = lit.save_subcorpus("Zola", {"author": ["Zola"]}, {})["id"]
    r = lit.compare(Q, group_subcorpora=[a, b], n_boot=0)
    assert r["units"]["attr"] == "author"            # authors are nested in these two groups
    assert [g["units"] for g in r["groups"]] == [2, 1]


def test_crossing_level_gives_a_note(tmp_path):
    docs = literary_docs()
    for i, d in enumerate(docs):
        d["meta"]["narrator"] = "first" if i % 2 else "third"   # varies within works
    c = Corpus(write_index(tmp_path / "c", docs, "T"))
    c.set_schema({"levels": ["work"]})
    r = c.compare(Q, group_attr="narrator", n_boot=0)
    assert r["units"]["attr"] is None and "cut(s) across" in r["units"]["note"]
    r = c.compare(Q, group_attr="narrator", n_boot=0, cluster="work")          # forced: pooled per group
    assert r["units"]["crossed"] == 8 and "not independent" in r["units"]["note"]


def test_unknown_unit(lit):
    with pytest.raises(ValueError, match="Unknown attribute"):
        lit.compare(Q, group_attr="author", cluster="volume")


# ----------------------------------------------------------------------------- values by hand
def test_compare_pooled_by_work_by_hand(lit):
    r = lit.compare(Q, group_attr="author", n_boot=300, seed=11)
    rels, H = {}, {}
    for a in ("Hugo", "Sand", "Zola"):
        pw = _per_work(lit, {a})
        h = np.array([v[0] for v in pw.values()], float)
        z = np.array([v[1] for v in pw.values()], float)
        rels[a] = h / z * 1e6
        H[a] = (h, z)
    g = {x["label"]: x for x in r["groups"]}
    for a in rels:
        assert g[a]["desc"]["n"] == len(rels[a])
        assert g[a]["desc"]["median"] == pytest.approx(np.median(rels[a]))
        assert g[a]["docs"] == sum(1 for d in lit.docs if d["author"] == a)
    kw = st.kruskal(*rels.values())
    assert r["kruskal"]["h"] == pytest.approx(kw.statistic) and r["kruskal"]["n"] == len(LIT_WORKS)
    pair = next(p for p in r["pairs"] if (p["a"], p["b"]) == ("Hugo", "Sand"))
    assert pair["mw_p"] == pytest.approx(st.mannwhitneyu(rels["Hugo"], rels["Sand"], alternative="two-sided").pvalue)
    assert pair["welch_p"] == pytest.approx(st.ttest_ind(rels["Hugo"], rels["Sand"], equal_var=False).pvalue)
    # cluster bootstrap = Lijffijt's bootstrap over the pooled works, same random stream
    rng = np.random.default_rng(11)
    boots = {a: stats.bootstrap_rel(*H[a], 300, rng) * 1e6 for a in ("Hugo", "Sand", "Zola")}
    exp = stats.bootstrap_pair(boots["Hugo"], boots["Sand"])
    assert pair["boot_p"] == pytest.approx(exp["boot_p"]) and pair["boot_lr_lo"] == pytest.approx(exp["boot_lr_lo"])
    # token level unchanged by the unit
    d = lit.compare(Q, group_attr="author", n_boot=0, cluster="documents")
    pd_ = next(p for p in d["pairs"] if (p["a"], p["b"]) == ("Hugo", "Sand"))
    assert pd_["ll"] == pytest.approx(pair["ll"]) and pd_["lr"] == pytest.approx(pair["lr"])


def test_documents_unit_equals_no_hierarchy(tmp_path, lit):
    plain = Corpus(write_index(tmp_path / "plain", literary_docs(), "Novels"))
    a = plain.compare(Q, group_attr="author", n_boot=200)
    b = lit.compare(Q, group_attr="author", n_boot=200, cluster="documents")
    for x, y in zip(a["pairs"], b["pairs"]):
        for k in ("mw_p", "welch_p", "boot_p", "ll"):
            assert x[k] == pytest.approx(y[k])
    assert a["units"]["attr"] is None and plain.schema["levels"] == []


def test_over_time_units(lit):
    r = lit.over_time(Q, bin_size=10, n_boot=200)
    assert r["units"]["attr"] == "work"
    assert [x["units"] for x in r["rows"]] == [2, 1, 2, 2, 1]
    assert r["spearman_docs"]["n"] == len(LIT_WORKS)
    pw = _per_work(lit)
    years = {w: y for _, w, y, _, _ in LIT_WORKS}
    x = [years[w] + 0.5 for w in pw]                 # a work's time: mean of its chapters' (year + 0.5)
    y = [h / z * 1e6 for h, z in pw.values()]
    assert r["spearman_docs"]["rho"] == pytest.approx(st.spearmanr(x, y).statistic)
    # one work in the period: no bootstrap CI
    assert r["rows"][1]["ci_lo"] is None and r["rows"][0]["ci_lo"] is not None
    d = lit.over_time(Q, bin_size=10, n_boot=200, cluster="documents")
    assert d["spearman_docs"]["n"] == lit.n_docs
    assert [x["pm"] for x in d["rows"]] == pytest.approx([x["pm"] for x in r["rows"]])   # pooled values unchanged


def test_lexical_diversity_units(lit):
    W = 20
    r = lit.lexical_diversity(group_attr="author", window=W)
    d = lit.lexical_diversity(group_attr="author", window=W, cluster="documents")
    assert r["units"]["attr"] == "work"
    docs = {x["doc"]: x for x in d["docs"]}
    for g in r["groups"]:
        # pooled values of the groups do not depend on the unit
        h = next(x for x in d["groups"] if x["label"] == g["label"])
        assert g["mattr"] == pytest.approx(h["mattr"]) and g["ttr"] == pytest.approx(h["ttr"])
    # per work: MATTR = window-weighted mean of its chapters' MATTR, Uber = mean of its chapters' Uber
    exp_m, exp_u = {}, {}
    for i, meta in enumerate(lit.docs):
        x = docs[i]
        if x["mattr"] is not None:
            nwin = x["tokens"] - W + 1
            a, b = exp_m.get(meta["work"], (0.0, 0))
            exp_m[meta["work"]] = (a + x["mattr"] * nwin, b + nwin)
        if x["uber"] is not None:
            exp_u.setdefault(meta["work"], []).append(x["uber"])
    hugo = [w for a, w, *_ in LIT_WORKS if a == "Hugo"]
    g = next(x for x in r["groups"] if x["label"] == "Hugo")
    assert g["desc_mattr"]["median"] == pytest.approx(np.median([exp_m[w][0] / exp_m[w][1] for w in hugo]))
    assert g["desc_uber"]["median"] == pytest.approx(np.median([np.mean(exp_u[w]) for w in hugo]))
    assert g["units_mattr"] == 3


# ----------------------------------------------------------------------------- why: type I error
def _simulate(n_sims, works, chapters, seed, n_boot=200, shape=2.0):
    """Two groups with the same distribution of work-level rates (no true difference);
    chapters of a work share its rate. Rejection rates at alpha = .05."""
    rng = np.random.default_rng(seed)
    rej = np.zeros(4)
    for _ in range(n_sims):
        G = []
        for _g in range(2):
            rate = rng.gamma(shape, 0.002 / shape, size=works)
            z = rng.integers(2000, 6000, size=(works, chapters)).astype(float)
            G.append((rng.poisson(rate[:, None] * z).astype(float), z))
        (ha, za), (hb, zb) = G
        r = np.random.default_rng(rng.integers(1 << 30))
        doc = stats.text_level_pair((ha / za).ravel(), (hb / zb).ravel())["mw_p"]
        work = stats.text_level_pair(ha.sum(1) / za.sum(1), hb.sum(1) / zb.sum(1))["mw_p"]
        bd = stats.bootstrap_pair(stats.bootstrap_rel(ha.ravel(), za.ravel(), n_boot, r),
                                  stats.bootstrap_rel(hb.ravel(), zb.ravel(), n_boot, r))["boot_p"]
        bw = stats.bootstrap_pair(stats.bootstrap_rel(ha.sum(1), za.sum(1), n_boot, r),
                                  stats.bootstrap_rel(hb.sum(1), zb.sum(1), n_boot, r))["boot_p"]
        rej += np.array([doc, work, bd, bw]) <= 0.05
    return rej / n_sims


def test_type_one_error_documents_vs_works():
    doc_mw, work_mw, doc_boot, work_boot = _simulate(400, works=12, chapters=8, seed=2)
    # chapters treated as independent: the nominal 5% becomes about 40%
    assert doc_mw > 0.25 and doc_boot > 0.25
    # works as units: close to 5% (Monte Carlo SE about 1.1 points)
    assert work_mw < 0.08 and work_boot < 0.09
