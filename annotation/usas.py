# SPDX-License-Identifier: GPL-3.0-or-later
"""USAS semantic tags (Rayson et al. 2004) added to an existing index, with PyMUSAS (Moore et al.
2026) and its rule-based models for English and French.

What is tagged
  Each token gets the first (most likely) of the tags PyMUSAS gives it, as the `sem` attribute:
  e.g. `M1` (moving, coming and going), `A5.1+` (evaluation: good), `Z1mf` (personal name), a
  portmanteau tag such as `W3/M4` (both geographical terms and shipping), `Z99` (not in the
  lexicon), `PUNCT` (punctuation) or `NUM` (numbers not in the lexicon).
  The tagger reads the word form, the lemma and the Universal POS tag of each token, so it works on
  any index (spaCy, TreeTagger, Sketch Engine import): the English model looks words up by lemma,
  then form ("dual"), with UPOS-labelled lexicon entries; the French one maps UPOS to the lexicon's
  POS ("upos2usas"). A multi-word expression found in the lexicon (English: "Northeastern Africa",
  "in front of") gives all its tokens the expression's tag; the French model has no multi-word
  lexicon. Among several matching entries, the "contextual" ranker prefers the longest expression,
  then a POS-specific to a POS-free entry, then the lemma to the form.
  Tagging is done sentence by sentence: an expression never spans two sentences. PyMUSAS's
  wildcard multi-word matching is made faster (speed_up), with the same results.

Departures from PyMUSAS (adjust(), listed in meta.json as semantic_tags.adjustments)
  deterministic        a fixed order among equally ranked matches (PyMUSAS's followed the hash seed)
  pos_backoff          English: UD-specific POS looked up under the lexicon's category first
  excluded_templates   English: "*_VERB *_PRON" (= A5.4+) is not used

Models (pymusas-models 0.3.3, CC BY-NC-SA 4.0, UCREL Research Centre)
  en  en_dual_none_contextual           English single-word and multi-word lexicons
  fr  fr_single_upos2usas_contextual    French single-word lexicon
  The models are spaCy pipelines. Their packages require pymusas < 0.4, which needs click < 8.1,
  which spaCy's command line no longer accepts; so they are not installed with pip but unpacked
  into models/usas/<name> (python -m annotation.usas --install-models, done by the Windows
  build), and loaded from there with PyMUSAS 0.4. An installed package of the same name also works.
"""
from __future__ import annotations

import functools
import json
import re
import sys
import time
from pathlib import Path

import numpy as np

MODELS = {"en": "en_dual_none_contextual", "fr": "fr_single_upos2usas_contextual"}
MODEL_VERSION = "0.3.3"
MODEL_SHA256 = {"en_dual_none_contextual": "4c588d46f2c16551adf5b3d45b492fc236e1c59079f55d9e53ca7b8565dfd819",
                "fr_single_upos2usas_contextual": "14ccd7e1ee65ddce84713da58367ca47a92e1fcefc3e8fc2131f8dbf6723e385"}
MODEL_URL = "https://github.com/UCREL/pymusas-models/releases/download/{m}-{v}/{m}-{v}-py3-none-any.whl"
MODELS_DIR = Path(__file__).resolve().parent.parent / "models" / "usas"
TAGSET_FILE = Path(__file__).resolve().parent / "usas_tagset.tsv"
SUFFIX_RE = re.compile(r"^([A-Z][a-z]?\d*(?:\.\d+)*)([+-]*)([a-z%@]*)$")


def model_path(name: str):
    """The unpacked model folder (models/usas/<name>), the installed package's name, or None."""
    import importlib.util
    folder = MODELS_DIR / name
    if (folder / "config.cfg").is_file():
        return folder
    return name if importlib.util.find_spec(name) is not None else None


def model_status() -> dict:
    """{lang: (installed, message)} for the PyMUSAS models."""
    import importlib.util
    out = {}
    has_pymusas = importlib.util.find_spec("pymusas") is not None and importlib.util.find_spec("spacy") is not None
    for lang, m in MODELS.items():
        if not has_pymusas:
            out[lang] = (False, "PyMUSAS is not installed (pip install pymusas, see requirements-build.txt)")
        elif model_path(m) is None:
            out[lang] = (False, f"the PyMUSAS model {m} is not installed (python -m annotation.usas --install-models)")
        else:
            out[lang] = (True, m)
    return out


def install_models(dest: Path = MODELS_DIR, cache: Path | None = None, log=print) -> list[Path]:
    """Download the model packages (checked against their SHA-256) and unpack the spaCy pipelines
    into dest/<name>, with their licence notice."""
    import hashlib
    import shutil
    import tempfile
    import urllib.request
    import zipfile
    out = []
    for name, sha in MODEL_SHA256.items():
        whl_name = f"{name}-{MODEL_VERSION}-py3-none-any.whl"
        whl = (cache or Path(tempfile.gettempdir())) / whl_name
        if not whl.is_file() or hashlib.sha256(whl.read_bytes()).hexdigest() != sha:
            url = MODEL_URL.format(m=name, v=MODEL_VERSION)
            log(f"Downloading {url}")
            whl.parent.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(url, whl)
        digest = hashlib.sha256(whl.read_bytes()).hexdigest()
        if digest != sha:
            whl.unlink()
            raise ValueError(f"SHA-256 mismatch for {whl_name}: {digest}")
        target = dest / name
        if target.exists():
            shutil.rmtree(target)
        prefix = f"{name}/{name}-{MODEL_VERSION}/"
        with zipfile.ZipFile(whl) as z:
            for m in z.infolist():
                if m.filename.startswith(prefix) and not m.is_dir():
                    t = target / m.filename[len(prefix):]
                    t.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(m) as src, open(t, "wb") as fh:
                        shutil.copyfileobj(src, fh)
        (target / "NOTICE.txt").write_text(
            f"{name} {MODEL_VERSION}, from pymusas-models (https://github.com/UCREL/pymusas-models), "
            "by the UCREL Research Centre, Lancaster University.\n"
            "Licence: Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0), "
            "https://creativecommons.org/licenses/by-nc-sa/4.0/\n", encoding="utf-8")
        log(f"  {name} -> {target}")
        out.append(target)
    return out


def load_tagger(lang: str):
    """A spaCy pipeline whose only component is PyMUSAS's rule-based tagger for `lang`."""
    if lang not in MODELS:
        raise ValueError(f"No USAS model for the language {lang!r} (English and French only)")
    import warnings
    import spacy
    import pymusas.spacy_api.taggers.rule_based  # noqa: F401  (registers the factory)
    where = model_path(MODELS[lang])
    if where is None:
        raise ValueError(f"The PyMUSAS model {MODELS[lang]} is not installed (python -m annotation.usas --install-models)")
    with warnings.catch_warnings():   # PyMUSAS re-registers its token extensions on each load
        warnings.filterwarnings("ignore", message="Overwritten the spaCy Token extension")
        model = spacy.load(where)
    return model, model.get_pipe("pymusas_rule_based_tagger")


# English: the lexicon's POS labels follow CLAWS-based USAS conventions, spaCy's follow Universal
# Dependencies. Where a word has no entry for its UPOS, these are the categories under which the
# same function words are listed (be/have/do: AUX -> VERB; our, what, relative that: PRON -> DET;
# than: ADP -> SCONJ; more, many, few, same: ADJ -> DET...), tried in order before PyMUSAS's
# POS-free entries, which may come from any POS (relative "that" -> A13.3 from "that|ADV", auxiliary
# "do" -> S1.1.3+ from "do|NOUN", a party).
POS_BACKOFF = {"AUX": ("VERB",), "PRON": ("DET",), "DET": ("PRON",), "ADP": ("SCONJ",),
               "SCONJ": ("ADP", "ADV"), "CCONJ": ("SCONJ", "ADV"), "ADJ": ("DET",)}


class _BackoffRule:
    """A SingleWordRule whose tokens without an entry for their UPOS are looked up under the
    POS_BACKOFF categories (the first that has an entry for the word), before the POS-free ones."""

    def __init__(self, rule, backoff=POS_BACKOFF):
        self.rule, self.backoff, self.lexicon = rule, backoff, rule.lexicon_collection

    def has(self, token, lemma, pos):
        return any(f"{x}|{pos}" in self.lexicon for x in (token, lemma, token.lower(), lemma.lower()))

    def mapped(self, token, lemma, pos):
        if pos in self.backoff and not self.has(token, lemma, pos):
            for alt in self.backoff[pos]:
                if self.has(token, lemma, alt):
                    return alt
        return pos

    def __call__(self, tokens, lemmas, pos_tags):
        return self.rule(tokens, lemmas, [self.mapped(t, lm, p) for t, lm, p in zip(tokens, lemmas, pos_tags)])

    def __getattr__(self, name):
        return getattr(self.rule, name)


# English multi-word templates left out: no word is specified, and the tag cannot hold for every
# match ("any verb + any pronoun" = A5.4+ Evaluation: Authentic would tag "thank you", "protect
# our", "make it"... about 3% of the tokens of the demo corpus).
EXCLUDED_TEMPLATES = {"en": frozenset({"*_VERB *_PRON"})}


class _FilterRule:
    """A rule whose matches of the excluded templates are dropped."""

    def __init__(self, rule, excluded):
        self.rule, self.excluded = rule, excluded

    def __call__(self, tokens, lemmas, pos_tags):
        return [[d for d in ds if d.lexicon_entry_match not in self.excluded]
                for ds in self.rule(tokens, lemmas, pos_tags)]

    def __getattr__(self, name):
        return getattr(self.rule, name)


def _specificity(d):
    """Tie-break among equally ranked matches: more words given literally first, then more literal
    characters, then the template and tags themselves (any fixed order)."""
    words = [x.rsplit("_", 1)[0] for x in d.lexicon_entry_match.split()]
    literal = [w for w in words if set(w) - {"*"}]
    return (-len(literal), -sum(len(w.replace("*", "")) for w in literal), d.lexicon_entry_match,
            d.semantic_tags)


def _deterministic_lowest_ranks(token_ranking_data, token_rankings, ranking_data_to_exclude=None):
    """ContextualRuleBasedRanker.get_global_lowest_ranks with a fixed order among matches of equal
    rank: PyMUSAS iterates a set there, so the choice between, e.g., "Middle_* East_*" (Z2) and
    "*_PROPN *_PROPN" (Z1mf), both of rank 2102111, changed with Python's hash seed."""
    import collections
    exclude = ranking_data_to_exclude or set()
    by_rank = collections.defaultdict(set)
    for token_data, token_ranking in zip(token_ranking_data, token_rankings):
        for data, rank in zip(token_data, token_ranking):
            if data not in exclude:
                by_rank[rank].add(data)
    lowest = [None] * len(token_ranking_data)
    for rank in sorted(by_rank):
        for data in sorted(by_rank[rank], key=_specificity):
            start, end = data.token_match_start_index, data.token_match_end_index
            if any(lowest[start:end]):
                continue
            for i in range(start, end):
                lowest[i] = data
    return lowest


def _adjustments(lang):
    return ["deterministic"] + (["pos_backoff"] if lang == "en" else []) + \
        (["excluded_templates"] if EXCLUDED_TEMPLATES.get(lang) else [])


def adjust(tagger, lang: str) -> list[str]:
    """This application's departures from stock PyMUSAS, recorded in meta.json:
    - deterministic: a fixed order among equally ranked matches (all languages);
    - pos_backoff: POS_BACKOFF on the English single-word rule (the French model maps UPOS itself);
    - excluded_templates: EXCLUDED_TEMPLATES dropped from the multi-word rule."""
    from pymusas.rankers.lexicon_entry import ContextualRuleBasedRanker
    from pymusas.taggers.rules.mwe import MWERule
    from pymusas.taggers.rules.single_word import SingleWordRule
    ContextualRuleBasedRanker.get_global_lowest_ranks = staticmethod(_deterministic_lowest_ranks)
    done = ["deterministic"]
    rules = []
    for r in tagger.rules:
        if lang == "en" and isinstance(r, SingleWordRule):
            r = _BackoffRule(r)
            done.append("pos_backoff")
        elif isinstance(r, MWERule) and EXCLUDED_TEMPLATES.get(lang):
            r = _FilterRule(r, EXCLUDED_TEMPLATES[lang])
            done.append("excluded_templates")
        rules.append(r)
    tagger.rules = rules
    return done


def speed_up(tagger) -> bool:
    """Make PyMUSAS's wildcard multi-word matching faster, with the same results.

    MWELexiconCollection.mwe_match tries every wildcard template of the n-gram's length that starts
    with `*` or with the n-gram's first character: about 400 regular expressions per bigram, 80% of
    the tagging time. A template can only match an n-gram whose k-th token starts with the literal
    part of the template's k-th token (the characters before its first `*`), since `*` stands for
    `[^\\s_]*` inside one token. So each template is indexed by the token with the longest literal
    prefix, only the templates whose prefix the n-gram has are tried (plus the few with no literal
    prefix at all), and the matches are returned in PyMUSAS's own order; the matches of an n-gram
    are kept for the next time it occurs (at most 2^20 n-grams). Returns False (nothing
    changed) for a collection with a POS mapper, which uses another lookup."""
    for rule in getattr(tagger, "rules", []):
        coll = getattr(rule, "mwe_lexicon_collection", None)
        if coll is None or coll.pos_mapper:
            continue
        from pymusas.lexicon_collection import LexiconType
        original = coll.mwe_match
        anchored: dict[int, dict] = {}
        anywhere: dict[int, list] = {}
        lengths: dict[int, dict] = {}
        for n, groups in coll.mwe_regular_expression_lookup.items():
            order = ["*"] + [c for c in groups if c != "*"]
            for g, c in enumerate(order):
                for i, (template, pattern) in enumerate(groups.get(c, {}).items()):
                    item = ((0 if c == "*" else 1, i), template, pattern)
                    toks = template.split(" ")
                    prefixes = [t.split("*", 1)[0] for t in toks]
                    k = max(range(len(toks)), key=lambda j: len(prefixes[j]))
                    if prefixes[k] and len(toks) == n:
                        anchored.setdefault(n, {}).setdefault((k, prefixes[k]), []).append(item)
                        lengths.setdefault(n, {}).setdefault(k, set()).add(len(prefixes[k]))
                    else:
                        anywhere.setdefault(n, []).append(item)
        lengths_sorted = {n: [(k, sorted(v)) for k, v in sorted(d.items())] for n, d in lengths.items()}

        @functools.lru_cache(maxsize=1 << 20)
        def wildcard(mwe_template, _anch=anchored, _any=anywhere, _len=lengths_sorted):
            toks = mwe_template.split(" ")
            n = len(toks)
            if n != len(mwe_template.split()):
                return tuple(original(mwe_template, LexiconType.MWE_WILDCARD))
            first = mwe_template[0]
            cands = list(_any.get(n, ()))
            table = _anch.get(n)
            if table:
                for k, ls in _len[n]:
                    t = toks[k]
                    for L in ls:
                        if L > len(t):
                            break
                        hit = table.get((k, t[:L]))
                        if hit:
                            cands.extend(hit)
            out = []
            for (grp, i), template, pattern in sorted(cands, key=lambda x: x[0]):
                if grp == 1 and template[0] != first:
                    continue          # PyMUSAS only tries the group of the n-gram's first character
                m = pattern.match(mwe_template)
                if m is not None and m.end() == len(mwe_template):
                    out.append(template)
            return tuple(out)

        def mwe_match(mwe_template, mwe_type):
            if mwe_type != LexiconType.MWE_WILDCARD or not mwe_template:
                return original(mwe_template, mwe_type)
            return list(wildcard(mwe_template))

        coll.mwe_match = mwe_match
        return True
    return False


def _read(idx: Path, attr: str):
    col = np.load(idx / f"{attr}.npy")
    lex = json.loads((idx / f"{attr}.lex.json").read_text(encoding="utf-8"))
    return col, lex


_WORKER = {}


def _init_worker(lang):
    import warnings
    warnings.filterwarnings("ignore", message="Overwritten the spaCy Token extension")
    nlp, tagger = load_tagger(lang)
    speed_up(tagger)
    adjusted = adjust(tagger, lang)
    _WORKER.update(nlp=nlp, tagger=tagger, adjusted=adjusted)


def _tag_batch(sentences):
    """[(words, lemmas, upos), ...] -> ([primary tag of each token], number of tokens in a
    multi-word expression); one spaCy Doc per sentence."""
    from spacy.tokens import Doc
    nlp, tagger = _WORKER["nlp"], _WORKER["tagger"]
    tags, mwe = [], 0
    for words, lemmas, upos in sentences:
        doc = tagger(Doc(nlp.vocab, words=words, lemmas=lemmas, pos=upos))
        for tok in doc:
            t = tok._.pymusas_tags
            tags.append(t[0] if t else "Z99")
            m = tok._.pymusas_mwe_indexes
            if m and m[0][1] - m[0][0] > 1:
                mwe += 1
    return tags, mwe


def tag_index(idx: Path, lang: str | None = None, log=print, processes: int = 1,
              batch_tokens: int = 20_000) -> dict:
    """Write sem.npy and sem.lex.json in the index folder and add `sem` to meta.json's attrs.
    Returns statistics: tokens, distinct tags, share of Z99 (unmatched), multi-word tokens."""
    idx = Path(idx)
    meta = json.loads((idx / "meta.json").read_text(encoding="utf-8"))
    lang = lang or meta.get("language")
    if lang not in MODELS:
        raise ValueError(f"The corpus's language is {lang or 'unknown'}: semantic tags exist for English and French "
                         "only")
    ok, msg = model_status()[lang]
    if not ok:
        raise ValueError(msg)
    words, wlex = _read(idx, "word")
    lemmas, llex = _read(idx, "lemma")
    pos, plex = _read(idx, "pos")
    plex = [_upos(p) for p in plex]
    sent = np.load(idx / "sent.npy")
    n = len(words)
    cuts = (np.flatnonzero(np.diff(sent)) + 1).tolist() if n else []
    bounds = list(zip([0] + cuts, cuts + [n])) if n else []

    def batches():
        cur, size = [], 0
        for a, z in bounds:
            w = [wlex[i] for i in words[a:z].tolist()]
            lm = [llex[i] or x for i, x in zip(lemmas[a:z].tolist(), w)]
            cur.append((w, lm, [plex[i] for i in pos[a:z].tolist()]))
            size += z - a
            if size >= batch_tokens:
                yield cur
                cur, size = [], 0
        if cur:
            yield cur

    processes = max(1, min(int(processes or 1), 16))
    log(f"Semantic tagging with PyMUSAS ({MODELS[lang]}), {processes} process{'es' if processes > 1 else ''} ...")
    out = np.zeros(n, dtype=np.int32)
    tags: dict[str, int] = {}
    mwe_tokens, done, t0 = 0, 0, time.time()
    if processes > 1:
        import multiprocessing as mp
        pool = mp.get_context("spawn").Pool(processes, initializer=_init_worker, initargs=(lang,))
        results = pool.imap(_tag_batch, batches(), chunksize=1)
    else:
        pool = None
        _init_worker(lang)
        results = map(_tag_batch, batches())
    try:
        for batch_tags, mwe in results:
            ids = []
            for t in batch_tags:
                i = tags.get(t)
                if i is None:
                    i = tags[t] = len(tags)
                ids.append(i)
            out[done:done + len(ids)] = ids
            done += len(ids)
            mwe_tokens += mwe
            el = time.time() - t0
            log(f"  {done:,}/{n:,} tokens, {done / max(el, 1e-9):,.0f} tok/s")
    finally:
        if pool is not None:
            pool.close()
            pool.join()
    if done != n:
        raise RuntimeError(f"tagged {done:,} tokens out of {n:,}")
    lex = [None] * len(tags)
    for t, i in tags.items():
        lex[i] = t
    np.save(idx / "sem.npy", out)
    (idx / "sem.lex.json").write_text(json.dumps(lex, ensure_ascii=False), encoding="utf-8")
    import importlib.metadata
    model_version = _WORKER["nlp"].meta.get("version", "") if "nlp" in _WORKER else ""
    if not model_version:
        nlp, _ = load_tagger(lang)
        model_version = nlp.meta.get("version", "")
    if "sem" not in meta["attrs"]:
        meta["attrs"] = list(meta["attrs"]) + ["sem"]
    z99 = tags.get("Z99")
    stats = {"tokens": n, "tags": len(tags), "unmatched": float((out == z99).mean()) if (z99 is not None and n) else 0.0,
             "mwe_tokens": mwe_tokens}
    meta["semantic_tags"] = {"tagger": f"PyMUSAS {importlib.metadata.version('pymusas')}",
                             "model": f"{MODELS[lang]} {model_version}".strip(),
                             "language": lang, "adjustments": _adjustments(lang),
                             "tagged": time.strftime("%Y-%m-%d %H:%M"), **stats}
    tmp = idx / "meta.json.tmp"
    tmp.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(idx / "meta.json")
    return stats


UPOS = {"ADJ", "ADP", "ADV", "AUX", "CCONJ", "DET", "INTJ", "NOUN", "NUM", "PART", "PRON", "PROPN", "PUNCT",
        "SCONJ", "SYM", "VERB", "X"}


def _upos(p: str) -> str:
    return p if p in UPOS else "X"


# --------------------------------------------------------------------------- tag descriptions
def tagset() -> dict:
    """USAS tag -> description, from UCREL's list of subcategories (usas_tagset.tsv)."""
    out = {}
    for line in TAGSET_FILE.read_text(encoding="utf-8").splitlines():
        if "\t" in line and not line.startswith("#"):
            k, v = line.split("\t", 1)
            out[k.strip()] = v.strip()
    return out


# Archer, Wilson & Rayson (2002), "Other symbols utilised"
SUFFIXES = {"m": "male", "f": "female", "n": "neuter", "c": "potential antecedent of conceptual anaphor",
            "i": "semantic idiom", "%": "rarity marker 1", "@": "rarity marker 2"}


def describe(tag: str, table: dict | None = None) -> str:
    """A description of a USAS tag: each part of a portmanteau tag (A/B), its polarity (+, -) and
    its letter suffixes (m, f, n, c, i)."""
    table = tagset() if table is None else table
    if tag in table:
        return table[tag]
    if tag == "PUNCT":
        return "Punctuation"
    if tag == "NUM":
        return "Number"
    parts = []
    for p in tag.split("/"):
        if p in table:
            parts.append(table[p])
            continue
        m = SUFFIX_RE.match(p)
        if not m:
            parts.append(f"{p} (not in the USAS tagset)")
            continue
        code, pol, suf = m.groups()
        key = next((k for k in (code + pol, code + pol[:1], code) if k in table), None)
        if key is None:
            parts.append(f"{p} (not in the USAS tagset)")
            continue
        d = table[key]
        if pol and key != code + pol:
            d += f" ({pol})"          # ++ comparative, +++ superlative (Archer et al. 2002)
        extra = [SUFFIXES[c] for c in suf if c in SUFFIXES]
        parts.append(d + (f" [{', '.join(extra)}]" if extra else ""))
    return " / ".join(parts)


def add_after_build(idx: Path, processes: int = 1, inverted_index: bool = True, log=print) -> dict:
    """--semantic-tags of build_corpus.py and import_vertical.py: tag the index just written."""
    st = tag_index(idx, log=log, processes=processes)
    if inverted_index and (Path(idx) / "word.inv.npy").exists():
        from app.invindex import build
        build(idx, ["sem"])
    log(f"Semantic tags: {st['tags']} distinct tags; {100 * st['unmatched']:.1f}% of tokens unmatched (Z99)")
    return st


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description="Add USAS semantic tags (sem) to a corpus index with PyMUSAS.")
    p.add_argument("index", type=Path, nargs="?", help="the corpus's index folder (data/corpora/<id>/index)")
    p.add_argument("--install-models", action="store_true",
                   help="download the English and French models into models/usas and stop")
    p.add_argument("--language", choices=sorted(MODELS), help="default: the corpus's language")
    p.add_argument("--n-process", type=int, default=1, help="worker processes (default 1)")
    p.add_argument("--no-inverted-index", action="store_true", help="do not add sem to the inverted index")
    a = p.parse_args(argv)
    if a.install_models:
        install_models()
        return None
    if a.index is None:
        p.error("give the index folder")
    try:
        st = tag_index(a.index, a.language, log=lambda m: print(m, flush=True), processes=a.n_process)
    except (ValueError, OSError, ImportError) as ex:
        sys.exit(str(ex))
    if not a.no_inverted_index and (a.index / "word.inv.npy").exists():
        from app.invindex import build
        print("Adding sem to the inverted index ...", flush=True)
        build(a.index, ["sem"])
    print(f"Done: {st['tags']} distinct tags; {100 * st['unmatched']:.1f}% of tokens unmatched (Z99); "
          f"{st['mwe_tokens']:,} tokens in multi-word expressions")
    return st


if __name__ == "__main__":
    main()
