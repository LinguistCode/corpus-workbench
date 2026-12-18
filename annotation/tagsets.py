# SPDX-License-Identifier: GPL-3.0-or-later
"""Map Sketch Engine / TreeTagger / FreeLing tags to Universal POS (UPOS).

The app needs a `pos` column with UPOS values (Petrov, Das & McDonald 2012; de Marneffe et al.
2021): punctuation and number masks, the distributional thesaurus and the pattern analyses read
it. Imported corpora keep their original tag in `tag`; `pos` is derived from it here.

The mapping is from tags alone (plus a few closed-class lemmas), so it is an approximation of
what a UD annotator would choose. Every choice that departs from a one-tag-one-UPOS table is
listed in docs/sketch-engine.md.

Tagsets
  tt-en      English TreeTagger tagset, public parameter file (Penn-based: NP, VV/VH, SENT, PP$, POS)
             and Sketch Engine's modified version (NNZ, NPZ, CDZ, PPZ, WPZ, Z, IN/that).
  tt-fr      French TreeTagger tagset (Achim Stein): NOM, VER:pres, DET:ART, PRP:det, ...
  freeling-fr  French FreeLing EAGLES positional tags (NCFS000, VMIP3S0, Fc, ...), as used by
             Sketch Engine's current French pipeline.
"""
from __future__ import annotations

import re

TAGSETS = ("tt-en", "tt-fr", "freeling-fr")
LANGUAGE = {"tt-en": "en", "tt-fr": "fr", "freeling-fr": "fr"}

# ----------------------------------------------------------------------------- English (TreeTagger)
_TT_EN = {
    "CC": "CCONJ", "CD": "NUM", "CDZ": "NUM", "DT": "DET", "PDT": "DET", "EX": "PRON", "FW": "X",
    "IN": "ADP", "IN/that": "SCONJ", "JJ": "ADJ", "JJR": "ADJ", "JJS": "ADJ", "LS": "X", "MD": "AUX",
    "NN": "NOUN", "NNS": "NOUN", "NNZ": "NOUN", "NNSZ": "NOUN",
    "NP": "PROPN", "NPS": "PROPN", "NPZ": "PROPN", "NPSZ": "PROPN",
    "PP": "PRON", "PPZ": "PRON", "PP$": "PRON",
    "RB": "ADV", "RBR": "ADV", "RBS": "ADV", "RP": "ADP", "TO": "PART", "UH": "INTJ",
    "WDT": "PRON", "WP": "PRON", "WPZ": "PRON", "WP$": "PRON", "WRB": "ADV",
    "Z": "PART", "POS": "PART", "SENT": "PUNCT", "SYM": "SYM", "$": "SYM", "#": "SYM",
}
for _p in ("", "D", "G", "N", "P", "Z"):
    _TT_EN["VV" + _p] = "VERB"
    _TT_EN["VB" + _p] = "AUX"      # be: AUX in UD English, as copula and as auxiliary
    _TT_EN["VH" + _p] = "VERB"     # have: AUX only before a past participle (see to_upos)
_EN_PARTICIPLE = {"VVN", "VBN", "VHN"}
_EN_SKIP = {"RB", "RBR", "RBS", "PP", "EX"}      # have (not) (you) been ...


def _tt_en(tag: str) -> str:
    u = _TT_EN.get(tag)
    if u is not None:
        return u
    if tag and not any(c.isalnum() for c in tag):   # `` '' ( ) , : and other punctuation tags
        return "PUNCT"
    return "X"


# ----------------------------------------------------------------------------- French (TreeTagger)
_TT_FR = {
    "ABR": "X", "ADJ": "ADJ", "ADV": "ADV", "INT": "INTJ", "NAM": "PROPN", "NOM": "NOUN",
    "NUM": "NUM", "PRP": "ADP", "PRP:det": "ADP", "PUN": "PUNCT", "PUN:cit": "PUNCT",
    "SENT": "PUNCT", "SYM": "SYM",
}
# KON covers both coordinating and subordinating conjunctions; UD French separates them.
FR_COORD = {"et", "ou", "mais", "ni", "car", "or"}
_FR_PARTICIPLE_TT = "VER:pper"


def _tt_fr(tag: str, lemma: str) -> str:
    u = _TT_FR.get(tag)
    if u is not None:
        return u
    if tag == "KON":
        return "CCONJ" if lemma.lower() in FR_COORD else "SCONJ"
    head = tag.split(":", 1)[0]
    if head == "DET":
        return "DET"
    if head == "PRO":
        return "PRON"
    if head == "VER":
        return "VERB"
    if tag and not any(c.isalnum() for c in tag):
        return "PUNCT"
    return "X"


# ----------------------------------------------------------------------------- French (FreeLing)
_FL_SYM = {"Ft", "Fz"}   # percent sign, other symbols


def _freeling_fr(tag: str) -> str:
    if not tag:
        return "X"
    c = tag[0]
    if c == "F":
        return "SYM" if tag in _FL_SYM else "PUNCT"
    t = tag[1:2]
    if c == "A":
        return "ADJ"
    if c == "C":
        return "SCONJ" if t == "S" else "CCONJ"
    if c == "D":
        return "DET"
    if c == "N":
        return "PROPN" if t == "P" else "NOUN"
    if c == "P":
        return "PRON"
    if c == "R":
        return "ADV"
    if c == "S":
        return "ADP"
    if c == "V":
        return "AUX" if t in ("A", "S") else "VERB"
    if c in ("Z", "W"):
        return "NUM"
    if c == "I":
        return "INTJ"
    return "X"


# ----------------------------------------------------------------------------- per sentence
def to_upos(tagset: str, tags: list[str], lemmas: list[str]) -> list[str]:
    """UPOS for one sentence. Context is used only for the auxiliary use of have / avoir / être."""
    n = len(tags)
    if tagset == "tt-en":
        out = [_tt_en(t) for t in tags]
        for i, t in enumerate(tags):
            if t.startswith("VH") and _followed_by(tags, i, _EN_PARTICIPLE.__contains__,
                                                    lambda x: x in _EN_SKIP or x.startswith("RB")):
                out[i] = "AUX"
        return out
    if tagset == "tt-fr":
        out = [_tt_fr(t, l) for t, l in zip(tags, lemmas)]
        for i in range(n):
            if not tags[i].startswith("VER"):
                continue
            lem = lemmas[i].lower()
            if lem == "être":
                out[i] = "AUX"
            elif lem == "avoir" and _followed_by(tags, i, lambda x: x == _FR_PARTICIPLE_TT,
                                                 lambda x: x == "ADV" or x.startswith("PRO:PER")):
                out[i] = "AUX"
        return out
    if tagset == "freeling-fr":
        out = [_freeling_fr(t) for t in tags]
        # FreeLing tags avoir VA (auxiliary) also as a main verb ("a un rôle"): AUX only before a
        # participle; être (VS) stays AUX, as copula and auxiliary (UD French).
        for i, t in enumerate(tags):
            if t.startswith("VA") and not _followed_by(tags, i, lambda x: x[:1] == "V" and x[2:3] == "P",
                                                       lambda x: x[:2] in ("RG", "RN") or x[:2] == "PP"):
                out[i] = "VERB"
        return out
    raise ValueError(f"Unknown tagset {tagset!r}; expected one of {', '.join(TAGSETS)}")


def _followed_by(tags, i, target, skippable, max_skip=3) -> bool:
    j, skipped = i + 1, 0
    while j < len(tags) and skipped <= max_skip:
        if target(tags[j]):
            return True
        if not skippable(tags[j]):
            return False
        j += 1
        skipped += 1
    return False


# ----------------------------------------------------------------------------- detection
_EAGLES = re.compile(r"^(?:[ACDNPRSVZ][A-Z0-9]{1,7}|F[a-z]{1,2}|W|I)$")


def detect_tagset(tags) -> str | None:
    """Guess the tagset from a sample of tags (a set or a counter of tag strings)."""
    tags = set(tags)
    if not tags:
        return None
    if tags & {"NOM", "NAM", "KON", "PRP:det", "DET:ART"} or any(t.startswith("VER:") for t in tags):
        return "tt-fr"
    if tags & {"NN", "NNS", "NP", "VV", "VVD", "VVZ", "IN/that", "SENT"}:
        return "tt-en"
    eagles = sum(bool(_EAGLES.match(t)) for t in tags)
    if eagles / len(tags) > 0.8 and any(len(t) >= 5 for t in tags):
        return "freeling-fr"
    return None

