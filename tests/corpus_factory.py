# SPDX-License-Identifier: GPL-3.0-or-later
"""Write a corpus index in the format of build_corpus.py from pre-tagged tokens (no spaCy needed)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

ATTRS = ["word", "lc", "lemma", "tag", "pos"]
WS_NONE, WS_SPACE, WS_NEWLINE = 0, 1, 2


def write_index(corpus_dir: Path, docs: list[dict], name: str = "Test corpus") -> Path:
    """docs: [{"file": "a.txt", "meta": {...}, "sents": [[(word, lemma, tag, pos), ...], ...]}, ...]"""
    out = Path(corpus_dir) / "index"
    out.mkdir(parents=True, exist_ok=True)
    lex = {a: {} for a in ATTRS}
    cols = {a: [] for a in ATTRS}
    ws, sent, doc_starts, docs_meta = [], [], [0], []
    sent_id = -1

    def ids(a, v):
        d = lex[a]
        if v not in d:
            d[v] = len(d)
        return d[v]

    for d in docs:
        for s in d["sents"]:
            sent_id += 1
            for word, lemma, tag, pos in s:
                for a, v in zip(ATTRS, (word, word.lower(), lemma, tag, pos)):
                    cols[a].append(ids(a, v))
                ws.append(WS_SPACE)
                sent.append(sent_id)
        if len(ws) > doc_starts[-1]:
            ws[-1] = WS_NEWLINE
        doc_starts.append(len(ws))
        docs_meta.append({"file": d["file"], **{k: str(v) for k, v in d.get("meta", {}).items()}})

    for a in ATTRS:
        np.save(out / f"{a}.npy", np.asarray(cols[a], np.int32))
        inv = [None] * len(lex[a])
        for s, i in lex[a].items():
            inv[i] = s
        (out / f"{a}.lex.json").write_text(json.dumps(inv, ensure_ascii=False), encoding="utf-8")
    np.save(out / "ws.npy", np.asarray(ws, np.uint8))
    np.save(out / "sent.npy", np.asarray(sent, np.int32))
    np.save(out / "doc_starts.npy", np.asarray(doc_starts, np.int64))
    (out / "docs.json").write_text(json.dumps(docs_meta, ensure_ascii=False), encoding="utf-8")
    meta = {"format": 1, "name": name, "n_tokens": len(ws), "n_docs": len(docs), "n_sentences": sent_id + 1,
            "attrs": ATTRS, "model": "test", "spacy_version": "-", "hyphenated_words": "kept", "built": "test"}
    (out / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return Path(corpus_dir)


# --------------------------------------------------------------------------- fixtures' content
# A small hand-tagged corpus whose query results can be counted by hand.
def T(text: str):
    """'word/lemma/TAG/POS ...' -> list of tuples."""
    return [tuple(t.split("/")) for t in text.split()]


HAND_DOCS = [
    {"file": "a/2001_one.txt", "meta": {"speaker": "A", "year": 2001}, "sents": [
        T("I/I/PRP/PRON fear/fear/VBP/VERB the/the/DT/DET fear/fear/NN/NOUN of/of/IN/ADP fear/fear/NN/NOUN ./././PUNCT"),
        T("They/they/PRP/PRON are/be/VBP/AUX afraid/afraid/JJ/ADJ of/of/IN/ADP change/change/NN/NOUN ./././PUNCT"),
    ]},
    {"file": "b/2005_two.txt", "meta": {"speaker": "B", "year": 2005}, "sents": [
        T("We/we/PRP/PRON fear/fear/VBP/VERB nothing/nothing/NN/NOUN ./././PUNCT"),
        T("Terror/terror/NN/NOUN of/of/IN/ADP war/war/NN/NOUN is/be/VBZ/AUX real/real/JJ/ADJ ./././PUNCT"),
    ]},
    {"file": "b/2009_three.txt", "meta": {"speaker": "B", "year": 2009}, "sents": [
        T("The/the/DT/DET U.S./U.S./NNP/PROPN is/be/VBZ/AUX God-fearing/god-fearing/JJ/ADJ ./././PUNCT"),
        T("Fear/fear/NN/NOUN ,/,/,/PUNCT fear/fear/NN/NOUN"),
    ]},
    {"file": "c/2013_four.txt", "meta": {"speaker": "C", "year": 2013}, "sents": [
        T("of/of/IN/ADP terror/terror/NN/NOUN and/and/CC/CCONJ fear/fear/NN/NOUN we/we/PRP/PRON were/be/VBD/AUX "
          "very/very/RB/ADV much/much/RB/ADV afraid/afraid/JJ/ADJ ./././PUNCT"),
    ]},
]


def random_docs(n_docs=60, seed=0):
    """A larger random corpus for property tests and endpoint smoke tests."""
    rng = np.random.default_rng(seed)
    vocab = [("the", "the", "DT", "DET"), ("a", "a", "DT", "DET"), ("nation", "nation", "NN", "NOUN"),
             ("nations", "nation", "NNS", "NOUN"), ("fear", "fear", "NN", "NOUN"), ("fears", "fear", "VBZ", "VERB"),
             ("hope", "hope", "NN", "NOUN"), ("hoped", "hope", "VBD", "VERB"), ("war", "war", "NN", "NOUN"),
             ("peace", "peace", "NN", "NOUN"), ("people", "people", "NNS", "NOUN"), ("is", "be", "VBZ", "AUX"),
             ("was", "be", "VBD", "AUX"), ("great", "great", "JJ", "ADJ"), ("free", "free", "JJ", "ADJ"),
             ("of", "of", "IN", "ADP"), ("that", "that", "IN", "SCONJ"), ("to", "to", "TO", "PART"),
             ("we", "we", "PRP", "PRON"), ("America", "America", "NNP", "PROPN"), ("2", "2", "CD", "NUM"),
             ("very", "very", "RB", "ADV"), ("and", "and", "CC", "CCONJ"), ("idea", "idea", "NN", "NOUN"),
             ("fact", "fact", "NN", "NOUN"), ("Fear", "fear", "NN", "NOUN")]
    p = np.linspace(3, 1, len(vocab))
    p /= p.sum()
    speakers = ["A", "B", "C"]
    docs = []
    for i in range(n_docs):
        sents = []
        for _ in range(int(rng.integers(3, 12))):
            k = int(rng.integers(3, 14))
            toks = [vocab[j] for j in rng.choice(len(vocab), size=k, p=p)]
            sents.append(toks + [(".", ".", ".", "PUNCT")])
        sp = speakers[i % 3]
        year = 2000 + (i % 20)
        docs.append({"file": f"{sp}/{year}_{i:03d}.txt",
                     "meta": {"speaker": sp, "year": year, "date": f"{year}-{1 + i % 12:02d}-15"}, "sents": sents})
    # an exact duplicate, to exercise the duplicate finder
    docs.append({**docs[0], "file": "A/2000_000-1.txt"})
    return docs


# ---------------------------------------------------------------- literary fixture
LIT_WORKS = [  # author, work, year of publication, chapters, rate of "fear" (work-level effect)
    ("Hugo", "Notre-Dame de Paris", 1831, 6, 0.10),
    ("Hugo", "Les Misérables", 1862, 8, 0.02),
    ("Hugo", "Quatrevingt-treize", 1874, 5, 0.06),
    ("Sand", "Indiana", 1832, 5, 0.01),
    ("Sand", "La Mare au diable", 1846, 4, 0.08),
    ("Sand", "Nanon", 1872, 5, 0.03),
    ("Zola", "Thérèse Raquin", 1867, 6, 0.12),
    ("Zola", "Germinal", 1885, 7, 0.02),
]


def literary_docs(seed: int = 3):
    """Chapters as documents, nested in works nested in authors; publication year only (no
    `date`); the frequency of `fear` varies between works, not between chapters of a work."""
    rng = np.random.default_rng(seed)
    filler = [("the", "the", "DT", "DET"), ("night", "night", "NN", "NOUN"), ("was", "be", "VBD", "AUX"),
              ("dark", "dark", "JJ", "ADJ"), ("she", "she", "PRP", "PRON"), ("walked", "walk", "VBD", "VERB"),
              ("to", "to", "TO", "PART"), ("church", "church", "NN", "NOUN"), ("and", "and", "CC", "CCONJ"),
              ("hope", "hope", "NN", "NOUN"), ("of", "of", "IN", "ADP"), ("people", "people", "NNS", "NOUN")]
    fear = ("fear", "fear", "NN", "NOUN")
    docs = []
    for author, work, year, n_ch, rate in LIT_WORKS:
        for ch in range(1, n_ch + 1):
            sents = []
            for _ in range(int(rng.integers(6, 14))):
                toks = [fear if rng.random() < rate else filler[int(rng.integers(len(filler)))]
                        for _ in range(int(rng.integers(5, 12)))]
                sents.append(toks + [(".", ".", ".", "PUNCT")])
            docs.append({"file": f"{author}/{work}/ch{ch:02d}.txt",
                         "meta": {"author": author, "work": work, "chapter": ch, "year": year}, "sents": sents})
    return docs
