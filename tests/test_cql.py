# SPDX-License-Identifier: GPL-3.0-or-later
"""CQL engine: hand-counted results on a tiny corpus, and a brute-force comparison on a random one.

Token positions of the hand corpus (documents in brackets, | = sentence boundary):
[0 I 1 fear 2 the 3 fear 4 of 5 fear 6 . | 7 They 8 are 9 afraid 10 of 11 change 12 .]
[13 We 14 fear 15 nothing 16 . | 17 Terror 18 of 19 war 20 is 21 real 22 .]
[23 The 24 U.S. 25 is 26 God-fearing 27 . | 28 Fear 29 , 30 fear]
[31 of 32 terror 33 and 34 fear 35 we 36 were 37 very 38 much 39 afraid 40 .]
"""
import itertools
import re

import numpy as np
import pytest

from app.cql import CQLError


def starts(c, q, **kw):
    s, _ = c.hits(q, **kw)
    return s.tolist()


@pytest.mark.parametrize("q, expected", [
    ('[lemma="fear"]', [1, 3, 5, 14, 28, 30, 34]),
    ('"fear"', [1, 3, 5, 14, 30, 34]),                              # bare string: word, case-sensitive
    ('"fear"%c', [1, 3, 5, 14, 28, 30, 34]),
    ('[lc="fear"] [lc="of"]', [3]),
    ('([lc="fear"] | [lc="terror"]) [lc="of"]', [3, 17]),           # 30 fear | 31 of crosses documents
    ('[lemma="be"] [lc="afraid"] [lc="of"]', [8]),
    ('[lemma="be"] []{0,3} [lc="afraid"]', [8, 36]),
    ('[pos="ADV"]+ [lc="afraid"]', [37, 38]),
    ('[tag="N.*" & !lemma="fear"]', [11, 15, 17, 19, 24, 32]),
    ('[tag="N.*" & lemma!="fear"]', [11, 15, 17, 19, 24, 32]),
    ('[lemma="fear" | lemma="terror"] [pos="CCONJ"]', [32]),
    ('[word="."]', [0, 6, 12, 16, 22, 27, 29, 40]),                  # regex: any one character
    ('[word=="."]', [6, 12, 16, 22, 27, 40]),                        # literal
    ('[lc=="u.s."]', [24]),
    ('[word="\\."] []', [6, 16, 27]),                                # crosses sentences, not documents
    ('[word="\\."] [] within s', []),
    ('[lemma="fear"] within <doc speaker="B"/>', [14, 28, 30]),
    ('[lemma="fear"] within <doc year="200[19]"/>', [1, 3, 5, 28, 30]),
    ('[lemma="fear"] [] within s within <doc speaker="A|C"/>', [1, 3, 5, 34]),
])
def test_hand_counts(hand_corpus, q, expected):
    assert starts(hand_corpus, q) == expected


def test_longest_match_per_start(hand_corpus):
    s, e = hand_corpus.hits('[lemma="be"] []{0,3} [lc="afraid"]')
    assert list(zip(s.tolist(), e.tolist())) == [(8, 10), (36, 40)]
    s, e = hand_corpus.hits('[pos="ADV"]* [lc="afraid"]')
    assert list(zip(s.tolist(), e.tolist())) == [(9, 10), (37, 40), (38, 40), (39, 40)]


def test_negation_counts_every_other_token(hand_corpus):
    assert len(starts(hand_corpus, '[lemma!="the"]')) == hand_corpus.N - 2


def test_subcorpus_restricts_hits(hand_corpus):
    sid = hand_corpus.save_subcorpus("B only", {"speaker": ["B"]}, {})
    sid = sid["id"] if isinstance(sid, dict) else sid
    try:
        assert starts(hand_corpus, '[lemma="fear"]', sid=sid) == [14, 28, 30]
    finally:
        hand_corpus.delete_subcorpus(sid)


@pytest.mark.parametrize("q", ['[lemma="("]', '[lemma="fear"', '[nosuchattr="x"]', '[lemma="a"] within <doc'])
def test_errors(hand_corpus, q):
    with pytest.raises(CQLError):
        hand_corpus.hits(q)


# --------------------------------------------------------------------------- brute force
def _brute(c, conds, within_s):
    """conds: list of (attr, regex, icase) for consecutive tokens. Reference implementation."""
    lex = {a: c.lexicon(a) for a in c.attrs}
    col = {a: np.asarray(c.attr(a)) for a in c.attrs}
    rx = [(a, re.compile(v, re.I if ic else 0)) for a, v, ic in conds]
    out = []
    for p in range(c.N):
        ok = True
        for k, (a, r) in enumerate(rx):
            q = p + k
            if q >= c.N or c.doc_id[q] != c.doc_id[p] or (within_s and c.sent[q] != c.sent[p]):
                ok = False
                break
            if not r.fullmatch(lex[a][col[a][q]]):
                ok = False
                break
        if ok:
            out.append(p)
    return out


TESTS = [("lemma", "fear", False), ("lc", "fear|hope", False), ("word", "fear", True), ("tag", "N.*", False),
         ("pos", "ADJ|ADV", False), ("lemma", "be", False), ("lc", ".*e", False), ("word", "[A-Z].*", False),
         ("tag", "\\.", False)]


@pytest.mark.parametrize("n", [1, 2, 3])
@pytest.mark.parametrize("within_s", [False, True])
def test_sequences_match_brute_force(random_corpus, n, within_s):
    rng = np.random.default_rng(n * 10 + within_s)
    for _ in range(12):
        conds = [TESTS[i] for i in rng.integers(0, len(TESTS), n)]
        q = " ".join(f'[{a}="{v}"%c]' if ic else f'[{a}="{v}"]' for a, v, ic in conds)
        if within_s:
            q += " within s"
        assert starts(random_corpus, q) == _brute(random_corpus, conds, within_s), q


def test_lc_equals_lowercased_word(random_corpus):
    c = random_corpus
    w = np.array(c.lexicon("word"), dtype=object)[np.asarray(c.attr("word"))]
    l = np.array(c.lexicon("lc"), dtype=object)[np.asarray(c.attr("lc"))]
    assert all(a.lower() == b for a, b in itertools.islice(zip(w, l), 5000))
