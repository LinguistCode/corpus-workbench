# SPDX-License-Identifier: GPL-3.0-or-later
"""Labels and global conditions in the CQL engine (app/cql.py)."""
import numpy as np
import pytest

from app.cql import CQLError, Matcher, parse

ATTRS = ("word", "lc", "lemma", "tag", "pos")


class FakeCorpus:
    """A tiny in-memory corpus with the interface Matcher uses."""

    def __init__(self, docs):
        # docs: list of documents; a document is a list of sentences; a sentence a list of
        # (word, lemma, tag, pos) tuples
        rows, doc_id, sent = [], [], []
        sid = 0
        for d, doc in enumerate(docs):
            for s in doc:
                for tok in s:
                    rows.append(tok)
                    doc_id.append(d)
                    sent.append(sid)
                sid += 1
        values = {"word": [r[0] for r in rows], "lc": [r[0].lower() for r in rows],
                  "lemma": [r[1] for r in rows], "tag": [r[2] for r in rows], "pos": [r[3] for r in rows]}
        self._lex, self._cols, self._idx = {}, {}, {}
        for a, vals in values.items():
            lex = sorted(set(vals))
            idx = {v: i for i, v in enumerate(lex)}
            self._lex[a], self._idx[a] = lex, idx
            self._cols[a] = np.array([idx[v] for v in vals], np.int32)
        self.N = len(rows)
        self.doc_id = np.array(doc_id, np.int32)
        self.sent = np.array(sent, np.int32)
        self.words = values["word"]

    def attr(self, name):
        return self._cols[name]

    def lexicon(self, name):
        return self._lex[name]

    def lex_index(self, name):
        return self._idx[name]


def T(spec):
    """'word/lemma/TAG/POS' -> tuple."""
    return tuple(spec.split("/"))


DOCS = [
    [  # doc 0
        [T(x) for x in "The/the/DT/DET fear/fear/NN/NOUN of/of/IN/ADP fear/fear/NN/NOUN itself/itself/PRP/PRON "
                       "./././PUNCT".split()],
        [T(x) for x in "They/they/PRP/PRON help/help/VBP/VERB because/because/IN/SCONJ help/help/NN/NOUN "
                       "helps/help/VBZ/VERB ./././PUNCT".split()],
    ],
    [  # doc 1
        [T(x) for x in "a/a/DT/DET big/big/JJ/ADJ dog/dog/NN/NOUN saw/see/VBD/VERB a/a/DT/DET cat/cat/NN/NOUN "
                       "and/and/CC/CCONJ the/the/DT/DET dog/dog/NN/NOUN ./././PUNCT".split()],
        [T(x) for x in "Dogs/dog/NNS/NOUN chase/chase/VBP/VERB cats/cat/NNS/NOUN ./././PUNCT".split()],
    ],
]


@pytest.fixture(scope="module")
def corpus():
    return FakeCorpus(DOCS)


def run(c, q, labels=False):
    query = parse(q, set(ATTRS), "word")
    return Matcher(c).run(query, np.arange(c.N), return_labels=labels)


def texts(c, q):
    s, e = run(c, q)
    return [" ".join(c.words[a:b]) for a, b in zip(s, e)]


# ------------------------------------------------------------------ parsing
def test_parse_labels_and_condition():
    q = parse('1:[] adj:"big" & 1.lemma = adj.lemma', set(ATTRS))
    assert q.labels == ["1", "adj"]
    assert q.condition is not None


@pytest.mark.parametrize("q", [
    '1:[] 2:[] & 1.lemma = 3.lemma',            # label never set
    '1:([] []) & 1.lemma = "x"',                 # label on a group
    '1:[] [lemma = 1.lemma & 1.lemma = _.lemma] & _.lemma = "x"',  # _ in a global condition
    'a:[lemma = a.lemma]',                       # a token referring to its own label
    '1:[] & 1.lemma < "x"',                      # < on strings
    '1:[] & 1.nope = "x"',                       # unknown attribute
    '1:[] & f(1.lemma) = "x"',                   # number vs string
    '1:[] & "a" = "b"',                          # no attribute
    'match:[]',                                  # reserved label
    '[lemma = match.lemma]',                     # match only in global conditions
    '(1:[] within s) [] & 1.lemma = "x"',        # inner within must cover the whole query
    '1:[] & 3 < 5',                              # constant comparison
    '[]{-1}',                                    # negative repetition
])
def test_parse_errors(q):
    with pytest.raises(CQLError):
        parse(q, set(ATTRS))


def test_old_syntax_unchanged():
    # dotted doc attributes and plain queries still parse
    q = parse('[lemma="fear" & tag="N.*"] within <doc year="200." />', set(ATTRS))
    assert q.labels == [] and q.condition is None and q.doc_filters == {"year": "200."}


# ------------------------------------------------------------------ global conditions
def test_same_lemma_label_to_label(corpus):
    # Sketch Engine: noun and verb with the same lemma within a sentence
    q = '(1:[tag="N.*"] []{0,3} 2:[tag="V.*"] within <s/>) & 1.lemma = 2.lemma & 1.lc != 2.lc'
    assert texts(corpus, q) == ["help helps"]


def test_cqp_spelling(corpus):
    assert texts(corpus, '1:[pos="NOUN"] []{0,3} 2:[pos="NOUN"] :: 1.lemma = 2.lemma within s') == ["fear of fear"]
    # dog ... dog spans a gap of 5
    assert texts(corpus, '1:[pos="NOUN"] []{0,5} 2:[pos="NOUN"] :: 1.lemma = 2.lemma within s') == [
        "fear of fear", "dog saw a cat and the dog"]


def test_inequality(corpus):
    assert texts(corpus, '1:[pos="DET"] 2:[] & 1.lemma != 2.lemma & 2.pos = "NOUN"') == [
        "The fear", "a cat", "the dog"]


def test_condition_filters_before_longest_match(corpus):
    # without the condition, the longest match from each "dog" would be 12 tokens long
    assert texts(corpus, '1:[lemma="dog"] []{0,10} 2:[] & 1.lemma = 2.lemma') == [
        "dog saw a cat and the dog . Dogs", "dog . Dogs"]
    assert texts(corpus, '1:[lemma="dog"] []{0,10} 2:[] & 1.lemma = 2.lemma within s') == [
        "dog saw a cat and the dog"]


def test_cross_attribute_comparison(corpus):
    # the form of one token equals the lemma of another
    # help/VBP ... helps/VBZ (lemma help); help/NN helps/VBZ; dog/NN ... Dogs/NNS (lemma dog)
    assert texts(corpus, '1:[] []{0,2} 2:[] & 1.word = 2.lemma & 1.tag != 2.tag') == [
        "help because help helps", "help helps", "dog . Dogs"]


def test_regex_on_label(corpus):
    assert texts(corpus, '1:[] 2:[] & 1.tag = "V.*" & 2.lemma = "BECAUSE"%c') == ["help because"]
    assert texts(corpus, '1:[] 2:[] & 2.lemma == "c.t"') == []


def test_or_and_precedence(corpus):
    # & binds tighter than |
    got = texts(corpus, '1:[pos="DET"] 2:[] & 2.lemma = "big" & 1.word = "a" | 2.lemma = "cat"')
    assert got == ["a big", "a cat"]
    got = texts(corpus, '1:[pos="DET"] 2:[] & 2.lemma = "big" & (1.word = "The" | 2.lemma = "cat")')
    assert got == []


def test_negation(corpus):
    assert texts(corpus, '1:[pos="DET"] 2:[] & !(2.pos = "NOUN")') == ["a big"]


def test_frequency(corpus):
    # lemma frequencies in the corpus: help 3, dog 3, fear 2, cat 2, big 1
    assert texts(corpus, '1:[pos="NOUN"] & f(1.lemma) >= 3') == ["help", "dog", "dog", "Dogs"]
    assert texts(corpus, '1:[pos="ADJ"] 2:[] & f(1.lemma) < f(2.lemma)') == ["big dog"]
    assert texts(corpus, '1:[pos="NOUN"] & 2 <= f(1.lemma) & f(1.lemma) < 3') == ["fear", "fear", "cat", "cats"]
    assert texts(corpus, '1:[pos="NOUN"] & 3 == f(1.word)') == []   # number on the left


def test_frequency_in_token(corpus):
    # CQP: f(attr) of the current token
    assert texts(corpus, '[pos="NOUN" & f(lemma) = 2]') == ["fear", "fear", "cat", "cats"]
    assert texts(corpus, '[pos="ADJ" & f(lemma) < 2]') == ["big"]


def test_distance(corpus):
    q = '1:[pos="NOUN"] []{0,5} 2:[pos="NOUN"] & distance(1, 2) = 2 within s'
    assert texts(corpus, q) == ["fear of fear", "Dogs chase cats"]
    assert texts(corpus, q.replace("distance(1, 2) = 2", "dist(2, 1) = -2")) == ["fear of fear", "Dogs chase cats"]
    s, e, L = run(corpus, '1:[pos="NOUN"] []{0,5} 2:[pos="NOUN"] & distabs(2, 1) >= 3 within s', labels=True)
    assert [list(r - s0) for r, s0 in zip(L, s)] == [[0, 6], [0, 3]]     # dog ... dog, cat ... dog


def test_match_and_matchend(corpus):
    assert texts(corpus, '[pos="DET"] []{0,2} [] & match.lemma = matchend.lemma') == []
    assert texts(corpus, '[pos="DET"] [] & matchend.pos = "ADJ"') == ["a big"]


# ------------------------------------------------------------------ labels
def test_label_positions_returned(corpus):
    s, e, L = run(corpus, '1:[pos="ADJ"] 2:[pos="NOUN"]', labels=True)
    assert len(s) == 1 and list(L[0]) == [s[0], s[0] + 1]


def test_label_reference_inside_token(corpus):
    # CQP: a:[] [pos = a.pos]
    assert texts(corpus, 'a:[pos="NOUN"] [pos != a.pos] [pos = a.pos]') == [
        "fear of fear", "dog . Dogs", "Dogs chase cats"]
    assert texts(corpus, 'a:[pos="NOUN"] [pos != a.pos] [tag = a.tag]') == ["fear of fear", "Dogs chase cats"]
    assert texts(corpus, '[_.pos = "ADJ"]') == ["big"]


def test_undefined_label_is_false(corpus):
    q = '[pos="DET"] a:[pos="ADJ"]? [pos="NOUN"]'
    assert texts(corpus, q + ' & a.lemma = "big"') == ["a big dog"]
    # the comparison is false when a is undefined, so its negation is true
    assert texts(corpus, q + ' & !(a.lemma = "big")') == ["The fear", "a cat", "the dog"]
    # definedness and implication (CQP: a -> a.pos = "ADJ")
    assert texts(corpus, q + ' & !a') == ["The fear", "a cat", "the dog"]
    assert texts(corpus, q + ' :: a -> a.lemma = "small"') == ["The fear", "a cat", "the dog"]


def test_label_in_repetition_keeps_last(corpus):
    s, e, L = run(corpus, '[lemma="big"] 1:[]{2}', labels=True)
    assert list(L[:, 0]) == [s[0] + 2]


def test_labels_in_alternatives(corpus):
    q = '(1:[pos="ADJ"] | [pos="DET"]) [pos="NOUN"] & 1 -> 1.lemma = "big"'
    assert texts(corpus, q) == ["The fear", "big dog", "a cat", "the dog"]


def test_labels_do_not_change_matches(corpus):
    for q in ['[pos="NOUN"] []{0,3} [pos="VERB"] within s', '[pos="DET"] []? [pos="NOUN"]', '"a" []* "dog"']:
        labelled = q.replace('[pos="NOUN"]', '1:[pos="NOUN"]', 1).replace('"a"', '1:"a"', 1)
        a, b = run(corpus, q), run(corpus, labelled)
        assert np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1])
