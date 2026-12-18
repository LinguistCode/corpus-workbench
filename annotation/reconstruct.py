# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild the running text of the documents of an index, to annotate it again.

The index keeps, after each token, what separated it from the next one (ws.npy): nothing
(WS_NONE), a space (WS_SPACE) or a line break (WS_NEWLINE). A document is rebuilt by joining its
tokens with these separators, one paragraph per line.

What the separators record depends on how the corpus was made:

* built with spaCy (build_corpus.py): each non-empty line of the text file is a paragraph,
  stripped of leading and trailing white space. WS_NONE / WS_SPACE come from spaCy's
  `whitespace_` (a single U+0020 space); any other white space inside a line (several spaces,
  a tab) was a token of its own that the index drops, marking the token before it WS_NEWLINE.
  A line break that is not followed by the start of a sentence is therefore such white space
  and is rebuilt as one space (each paragraph starts a sentence in build_corpus.py). The text
  is rebuilt exactly, except that runs of white space inside a line become a single space, and
  that such a run is taken for a paragraph break when spaCy started a sentence right after it;
* built with unitok + TreeTagger, or imported from vertical files with glue (<g/>): WS_NONE
  where the tokeniser saw no space, WS_SPACE elsewhere, WS_NEWLINE at the end of a paragraph
  (<p>, <head>). The words are those of the index (after uninorm's character normalisation for
  unitok); a vertical file without <p> gives one paragraph per document;
* imported from vertical files without any glue: the spacing is not known. Every separator is
  WS_SPACE, so the text is *detokenised* with the punctuation and clitic rules below
  (`detokenise`), and is only an approximation of the original.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

WS_NONE, WS_SPACE, WS_NEWLINE = 0, 1, 2
WS_RUN = 3          # here only: white space other than one space inside a line, rebuilt as two spaces
# a paragraph longer than this (characters) is cut at the next sentence boundary, so that a
# document without paragraph marks (a vertical file without <p>) is not annotated as one string
MAX_PARAGRAPH = 100_000

# ------------------------------------------------------------------------- heuristic detokeniser
# Used only when the index holds no spacing information (see module docstring).
NO_SPACE_BEFORE = {",", ".", ";", ":", "!", "?", "%", ")", "]", "}", "…", "...", "”", "’", "''"}
NO_SPACE_AFTER = {"(", "[", "{", "“", "‘", "``"}
EN_CLITICS = re.compile(r"^(?:['’](?:s|re|ve|m|ll|d|S|RE|VE|M|LL|D)|n['’]t|N['’]T|['’])$")
EN_CURRENCY = {"$", "£", "€", "#"}
# French typography: a (narrow no-break) space before ; : ! ? » and after «, none after an
# elided word (l', qu'), none before a hyphenated clitic pronoun (a -t-il, dit -elle).
FR_SPACE_BEFORE = {";", ":", "!", "?", "»"}
FR_NO_SPACE_AFTER = NO_SPACE_AFTER
FR_ELIDED = re.compile(r"^(?:[cdjlmnst]|qu|jusqu|lorsqu|puisqu|quoiqu|presqu)['’]$", re.IGNORECASE)
FR_HYPHEN_CLITIC = re.compile(r"^-(?:t-)?(?:je|tu|il|elle|on|nous|vous|ils|elles|le|la|les|lui|leur|"
                              r"moi|toi|y|en|ce|là|ci|même|mêmes)$", re.IGNORECASE)


def detokenise(words: list[str], lang: str | None) -> list[int]:
    """Spacing for a run of tokens (one paragraph) whose spacing is unknown: WS_NONE or WS_SPACE
    after each token (the last one gets WS_SPACE). Rules: no space before closing punctuation
    or after opening brackets and quotes; straight double quotes alternate between opening and
    closing within the run; English clitics and possessives ('s, n't, 're) are attached to the
    word before them and currency signs to the number after them; French: space kept before
    ; : ! ? » and after « (French typography), none after an elided word (l', qu') or before a
    hyphenated clitic (-t-il)."""
    fr = lang == "fr"
    n = len(words)
    out = [WS_SPACE] * n
    open_quote = False
    for i in range(n - 1):
        w, nxt = words[i], words[i + 1]
        glue = False
        # after w
        if w in (FR_NO_SPACE_AFTER if fr else NO_SPACE_AFTER):
            glue = True
        elif w == '"':
            open_quote = not open_quote
            glue = open_quote                     # opening quote: glued to the next word
        elif fr and FR_ELIDED.match(w):
            glue = True
        elif not fr and w in EN_CURRENCY and nxt[:1].isdigit():
            glue = True
        # before nxt
        if fr and nxt in FR_SPACE_BEFORE:
            pass                                  # French: space before ; : ! ? »
        elif nxt in NO_SPACE_BEFORE:
            glue = True
        elif nxt == '"' and open_quote:
            glue = True                           # closing quote: glued to the word before
        elif not fr and EN_CLITICS.match(nxt) and w[:1].isalnum():
            glue = True
        elif fr and FR_HYPHEN_CLITIC.match(nxt):
            glue = True
        out[i] = WS_NONE if glue else WS_SPACE
    return out


# ------------------------------------------------------------------------- the index
class IndexText:
    """The words, separators, sentence ids and document boundaries of an index folder."""

    def __init__(self, index_dir: Path):
        index_dir = Path(index_dir)
        self.dir = index_dir
        self.meta = json.loads((index_dir / "meta.json").read_text(encoding="utf-8"))
        self.words = json.loads((index_dir / "word.lex.json").read_text(encoding="utf-8"))
        self.word = np.load(index_dir / "word.npy")
        self.ws = np.load(index_dir / "ws.npy")
        self.sent = np.load(index_dir / "sent.npy")
        self.doc_starts = np.load(index_dir / "doc_starts.npy")
        self.docs = json.loads((index_dir / "docs.json").read_text(encoding="utf-8"))
        self.n_docs = len(self.doc_starts) - 1
        self.spacing = spacing_of(self.meta, self.ws)
        lang = self.meta.get("language")
        self.language = lang if lang in ("en", "fr") else None

    def paragraphs(self, d: int) -> list[str]:
        """The paragraphs of document d (see the module docstring)."""
        a, z = int(self.doc_starts[d]), int(self.doc_starts[d + 1])
        if a == z:
            return []
        words = [self.words[i] for i in self.word[a:z].tolist()]
        ws = self.ws[a:z].astype(np.int64)
        sent = self.sent[a:z]
        new_sent = np.ones(z - a, dtype=bool)            # token k+1 starts a sentence
        new_sent[:-1] = sent[1:] != sent[:-1]
        # a line break inside a sentence is white space spaCy kept as a token (see docstring)
        ws = np.where((ws == WS_NEWLINE) & ~new_sent, WS_RUN, ws)
        ws[-1] = WS_NEWLINE
        breaks = np.flatnonzero(ws == WS_NEWLINE)
        paras, start = [], 0
        for b in breaks.tolist():
            pw, pws = words[start:b + 1], ws[start:b + 1].tolist()
            if self.spacing == "unknown":
                pws = detokenise(pw, self.language)
            paras.extend(_join(pw, pws, new_sent[start:b + 1]))
            start = b + 1
        return paras

    def text(self, d: int) -> str:
        return "\n".join(self.paragraphs(d))


def _join(words, ws, new_sent) -> list[str]:
    """Join one paragraph; cut it at a sentence boundary when it grows past MAX_PARAGRAPH."""
    out, buf, size = [], [], 0
    last = len(words) - 1
    for k, (w, s) in enumerate(zip(words, ws)):
        buf.append(w)
        size += len(w) + 1
        if k == last:
            break
        if size > MAX_PARAGRAPH and new_sent[k]:
            out.append("".join(buf).strip())
            buf, size = [], 0
            continue
        if s != WS_NONE:
            buf.append("  " if s == WS_RUN else " ")
    if buf:
        out.append("".join(buf).strip())
    return [p for p in out if p]


def spacing_of(meta: dict, ws: np.ndarray) -> str:
    """"exact" when the index records where the spaces were, else "unknown".

    Corpora built from text files (spaCy, unitok + TreeTagger) always record it. A vertical
    import records it if the file had glue marks (<g/>): import_vertical.py writes `spacing`
    in meta.json; for older imports, an index with no token followed by WS_NONE had none."""
    if meta.get("annotation") != "vertical":
        return "exact"
    if meta.get("spacing") in ("glue", "none"):
        return "exact" if meta["spacing"] == "glue" else "unknown"
    return "exact" if bool((ws == WS_NONE).any()) else "unknown"


def preview(index_dir: Path, n_chars: int = 600) -> dict:
    """What re-annotation would see: the spacing status and the start of the first document."""
    it = IndexText(index_dir)
    txt = ""
    for d in range(it.n_docs):
        txt = it.text(d)
        if txt:
            break
    cut = len(txt) > n_chars
    return {"spacing": it.spacing, "language": it.language, "text": txt[:n_chars].rstrip() + ("…" if cut else ""),
            "first_doc": it.docs[d].get("file", "") if it.n_docs else "",
            # a line break before the end of some document: the index knows paragraphs
            "paragraph_marks": bool((it.ws == WS_NEWLINE).sum() > it.n_docs)}
