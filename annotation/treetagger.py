# SPDX-License-Identifier: GPL-3.0-or-later
"""Local approximation of Sketch Engine's annotation: unitok tokenisation + TreeTagger tagging
and lemmatisation, followed by the post-processing that Sketch Engine applies.

Neither tool can be bundled here (TreeTagger's licence does not allow redistribution, and
unitok is not on PyPI: the PyPI package called `unitok` is an unrelated project). Install both
on the machine that builds the index (see docs/sketch-engine.md) and give their folders with
--treetagger and --unitok.

Steps (all files are written to a temporary folder)
  1. text -> <doc>/<p> markup, one paragraph per non-empty line (as in build_corpus.py)
  2. uninorm (if present) | unitok <language config>   -> one token per line, <g/> glue
  3. clitic splitting, if the tokeniser left clitics attached (it's -> it 's; l'homme -> l' homme)
  4. tree-tagger -quiet -token -lemma -sgml -no-unknown <language>.par
  5. Sketch Engine conventions (English), as documented on the tagset page or observed in a
     Sketch Engine export (see docs/sketch-engine.md for the evidence of each rule):
       noun/number + possessive 's or ' -> one token, tag + Z (NNZ, NNSZ, NPZ, NPSZ, CDZ)
       other possessive POS -> Z; PP$ -> PPZ; WP$ -> WPZ
       lemma of "an" (DT) -> "a"; lemma of would / 'd (MD) -> "would"; lemma of the en dash -> "-"
       lemma @card@ / @ord@ of a token with a digit -> [number]
     and for both languages: unknown lemma -> the word form; ambiguous lemma a|b -> a.
  6. the resulting vertical file is indexed by annotation.vertical.
"""
from __future__ import annotations

import html
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .index_writer import IndexBuilder
from .vertical import STRUCT_RE, VerticalReader

PAR_FILES = {"en": ("english.par", "english-utf8.par"), "fr": ("french.par", "french-utf8.par")}
UNITOK_CONFIGS = {"en": "english.py", "fr": "french.py"}
TAGSET = {"en": "tt-en", "fr": "tt-fr"}

# clitics that Sketch Engine's English tokenisation separates (observed: it 's, do n't, ca n't, I 've)
EN_CLITIC = re.compile(r"^(.+?)(n['’]t|['’](?:s|re|ve|m|ll|d))$", re.IGNORECASE)
EN_PLURAL_POSS = re.compile(r"^(.+[sS])(['’])$")
FR_ELISION = re.compile(r"^((?:[cdjlmnst]|qu|jusqu|lorsqu|puisqu|quoiqu|presqu)['’])(.+)$", re.IGNORECASE)

POSS_NOUN = {"NN": "NNZ", "NNS": "NNSZ", "NP": "NPZ", "NPS": "NPSZ", "CD": "CDZ"}
POSS_FORMS = {"'s", "’s", "'", "’", "'S", "’S"}


# ----------------------------------------------------------------------------- locating the tools
def find_treetagger(root: Path, lang: str):
    root = Path(root)
    exe = next((p for p in (root / "bin" / "tree-tagger", root / "bin" / "tree-tagger.exe",
                            root / "tree-tagger", root / "tree-tagger.exe") if p.is_file()), None)
    if exe is None:
        sys.exit(f"TreeTagger not found in {root} (expected bin/tree-tagger)")
    par = next((p for d in (root / "lib", root) for n in PAR_FILES[lang] for p in [d / n] if p.is_file()), None)
    if par is None:
        sys.exit(f"No {' or '.join(PAR_FILES[lang])} in {root / 'lib'}: download the {lang} parameter file "
                 "from the TreeTagger page and unpack it into lib/")
    return exe, par


def unitok_command(root: Path, lang: str) -> list[list[str]]:
    """Commands to pipe the text through: [uninorm], unitok. Follows the usage given on corpus.tools:
    python uninorm.py < input.txt | python unitok.py --trim 100 configs/english.py"""
    root = Path(root)
    unitok = root / "unitok.py"
    if not unitok.is_file():
        sys.exit(f"unitok.py not found in {root}")
    cfg = root / "configs" / UNITOK_CONFIGS[lang]
    if not cfg.is_file():
        other = root / "configs" / "other.py"
        if not other.is_file():
            sys.exit(f"No unitok configuration for {lang} in {root / 'configs'}")
        print(f"warning: no {cfg.name} in unitok's configs; using other.py (whitespace and punctuation only)",
              file=sys.stderr)
        cfg = other
    # -X utf8: UTF-8 stdin/stdout even where PYTHONUTF8 is ignored (-E or -I, as in the Windows
    # app); runscript.py keeps the script's folder on sys.path even in isolated mode (-I)
    flags = (["-E"] if sys.flags.ignore_environment else []) + (["-s"] if sys.flags.no_user_site else [])
    py = [sys.executable, *flags, "-X", "utf8", str(Path(__file__).with_name("runscript.py"))]
    cmds = []
    if (root / "uninorm.py").is_file():
        cmds.append(py + [str(root / "uninorm.py")])
    cmds.append(py + [str(unitok), "--trim", "100", str(cfg)])
    return cmds


# ----------------------------------------------------------------------------- steps
def write_markup(paragraphs_per_doc, path: Path):
    """Each document as <doc n="i"> with one <p> per paragraph. < and > in the text are escaped
    so that the tokeniser cannot read them as markup."""
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for i, paras in enumerate(paragraphs_per_doc):
            f.write(f'<doc n="{i}">\n')
            for para in paras:
                f.write("<p>\n" + para.replace("<", "&lt;").replace(">", "&gt;") + "\n</p>\n")
            f.write("</doc>\n")


def run_pipeline(cmds: list[list[str]], src: Path, dst: Path):
    """src | cmd1 | cmd2 ... > dst, without a shell."""
    procs = []
    # unitok and uninorm read stdin and write stdout with Python's default encoding, which is the
    # ANSI code page on Windows (e.g. cp1252): force UTF-8 for the child processes.
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    with open(src, "rb") as fin, open(dst, "wb") as fout:
        prev = fin
        for k, cmd in enumerate(cmds):
            last = k == len(cmds) - 1
            p = subprocess.Popen(cmd, stdin=prev, stdout=fout if last else subprocess.PIPE, env=env)
            if prev is not fin:
                prev.close()
            prev = p.stdout
            procs.append(p)
        failed = None
        while failed is None and None in [q.poll() for q in procs]:   # poll every process
            failed = next(((cmd, q.returncode) for q, cmd in zip(procs, cmds) if q.returncode), None)
            if failed is None:
                time.sleep(0.05)
        if failed is None:
            failed = next(((cmd, q.returncode) for q, cmd in zip(procs, cmds) if q.returncode), None)
        if failed:
            # stop the rest of the pipe: on Windows a process still writing to dst keeps it
            # locked, and the temporary folder could not be removed
            for q in procs:
                if q.poll() is None:
                    q.kill()
        for q in procs:     # every process has exited (and closed its files) before we return
            q.wait()
    if failed:
        cmd, code = failed
        sys.exit(f"{' '.join(cmd)} failed with exit code {code}")


def _split_token(tok: str, lang: str) -> list[str]:
    if lang == "en":
        m = EN_CLITIC.match(tok)
        if m and m.group(1).isalpha():
            return [m.group(1), m.group(2)]
        m = EN_PLURAL_POSS.match(tok)
        if m and m.group(1).isalpha():
            return [m.group(1), m.group(2)]
    elif lang == "fr":
        m = FR_ELISION.match(tok)
        if m and m.group(2)[:1].isalpha():
            return [m.group(1), m.group(2)]
    return [tok]


# words that unitok's French configuration splits at the apostrophe although they are one word
FR_REJOIN = [("aujourd", "'", "hui")]


def _rejoin(lines, lang):
    """Re-join glued token sequences listed in FR_REJOIN (aujourd ' hui -> aujourd'hui)."""
    if lang != "fr":
        yield from lines
        return
    seqs = [[p.lower() for p in seq] for seq in FR_REJOIN]
    span = max(2 * len(seq) - 1 for seq in seqs)
    buf: list[str] = []
    for line in lines:
        buf.append(line.rstrip("\n").rstrip("\r"))
        if len(buf) < span:
            continue
        yield from _flush_rejoin(buf, seqs, keep=span - 1)
    yield from _flush_rejoin(buf, seqs, keep=0)


def _flush_rejoin(buf, seqs, keep):
    while len(buf) > keep:
        for seq in seqs:
            n = 2 * len(seq) - 1
            win = buf[:n]
            if len(win) == n and all(win[2 * k].lower() == seq[k] for k in range(len(seq))) \
                    and all(win[2 * k + 1] == "<g/>" for k in range(len(seq) - 1)):
                del buf[:n]
                yield "".join(win[0::2])
                break
        else:
            yield buf.pop(0)


def prepare_tagger_input(tok_path: Path, out_path: Path, lang: str) -> int:
    """Tokeniser output -> TreeTagger input: decode entities, split clitics (glued), protect
    tokens that look like markup. Returns the number of <doc> structures seen."""
    n_docs = 0
    with open(tok_path, encoding="utf-8", errors="replace") as fin, \
            open(out_path, "w", encoding="utf-8", newline="\n") as fout:
        for line in _rejoin(fin, lang):
            line = line.rstrip("\n").rstrip("\r")
            if not line.strip():
                continue
            if STRUCT_RE.match(line):
                if line.startswith("<doc"):
                    n_docs += 1
                fout.write(line + "\n")
                continue
            tok = html.unescape(line.split("\t", 1)[0])
            parts = _split_token(tok, lang)
            for k, part in enumerate(parts):
                if k:
                    fout.write("<g/>\n")
                if part.startswith("<") and part.endswith(">"):
                    part = part.replace("<", "&lt;").replace(">", "&gt;")
                fout.write(part + "\n")
    return n_docs


def _lemma(word: str, tag: str, lemma: str) -> str:
    if lemma in ("<unknown>", "", "-"):
        return word
    if "|" in lemma and len(lemma) > 1:
        lemma = lemma.split("|", 1)[0]
    if lemma in ("@card@", "@ord@") and any(c.isdigit() for c in word):
        return "[number]"
    return lemma


def ske_postprocess(lines, lang: str):
    """TreeTagger output lines -> final vertical lines (word, tag, lemma)."""
    out: list[str] = []
    last_tok = None          # index in out of the last token line
    glued = False            # a <g/> since the last token
    for line in lines:
        line = line.rstrip("\n").rstrip("\r")
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) < 3 or (STRUCT_RE.match(line) and len(parts) == 1):
            if line == "<g/>":
                glued = True
            elif STRUCT_RE.match(line):
                glued = False
                last_tok = None if not line.startswith("<g") else last_tok
            out.append(line)
            continue
        word, tag, lemma = parts[0], parts[1], parts[2]
        if word.startswith("&lt;") and word.endswith("&gt;"):
            word = html.unescape(word)
        lemma = _lemma(word, tag, lemma)
        if lang == "en":
            if tag == "POS" and word in POSS_FORMS and glued and last_tok is not None:
                pw, pt, pl = out[last_tok].split("\t")
                if pt in POSS_NOUN and out[-1] == "<g/>":
                    out.pop()   # the glue between noun and 's
                    out[last_tok] = f"{pw}{word}\t{POSS_NOUN[pt]}\t{pl}"
                    glued = False
                    continue
            tag = {"POS": "Z", "PP$": "PPZ", "WP$": "WPZ"}.get(tag, tag)
            if word == "–":       # en dash (uninorm maps all dashes to it): lemma "-" in SkE
                lemma = "-"
            if tag == "DT" and word == "an":
                lemma = "a"
            elif tag == "MD" and word.lower() in ("would", "'d", "’d"):
                lemma = "would"
        out.append(f"{word}\t{tag}\t{lemma}")
        last_tok = len(out) - 1
        glued = False
    return out


# ----------------------------------------------------------------------------- entry point
def build(paragraphs_per_doc, docs_meta, lang: str, treetagger: Path, unitok: Path | None,
          tokenizer_cmd: list[list[str]] | None = None, keep_dir: Path | None = None) -> tuple[IndexBuilder, dict]:
    """Annotate documents (lists of paragraphs) and return the filled IndexBuilder and meta entries."""
    exe, par = find_treetagger(treetagger, lang)
    cmds = tokenizer_cmd or unitok_command(unitok, lang)
    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix="tt-", dir=keep_dir, ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp)
        write_markup(paragraphs_per_doc, tmp / "input.txt")
        print("Tokenising with unitok ...", flush=True)
        run_pipeline(cmds, tmp / "input.txt", tmp / "tokens.vert")
        n = prepare_tagger_input(tmp / "tokens.vert", tmp / "tagger_in.txt", lang)
        if n != len(docs_meta):
            sys.exit(f"The tokeniser returned {n} <doc> structures for {len(docs_meta)} documents: "
                     "it must pass XML markup through unchanged")
        print(f"Tagging with TreeTagger ({par.name}) ...", flush=True)
        run_pipeline([[str(exe), "-quiet", "-token", "-lemma", "-sgml", "-no-unknown", str(par)]],
                     tmp / "tagger_in.txt", tmp / "tagged.vert")
        with open(tmp / "tagged.vert", encoding="utf-8", errors="replace") as f:
            final = ske_postprocess(f, lang)
        (tmp / "final.vert").write_text("\n".join(final) + "\n", encoding="utf-8")
        reader = VerticalReader(["word", "tag", "lemma"], TAGSET[lang])
        b = reader.build([tmp / "final.vert"])
    if len(b.docs_meta) != len(docs_meta):
        sys.exit(f"Internal error: {len(b.docs_meta)} documents indexed for {len(docs_meta)} files")
    b.docs_meta = [docs_meta[int(m["n"])] for m in b.docs_meta]
    meta = {
        "model": f"unitok + TreeTagger ({par.name})",
        "annotation": "treetagger",
        "tagset": TAGSET[lang],
        "language": lang,
        "hyphenated_words": "kept",
    }
    print(f"Annotated {b.n_tokens:,} tokens in {time.time() - t0:.0f}s")
    return b, meta
