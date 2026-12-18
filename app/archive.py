# SPDX-License-Identifier: GPL-3.0-or-later
"""Portable corpus archives: an indexed corpus in one .zip file, to move it to another computer
or to keep it with a publication, and its import.

Layout of an archive
  lexidion.json           the manifest (corpus-workbench.json in archives written before 1.3.2): archive_format, index_format (meta.json's "format"), the
                          version of the app that wrote it, when, the corpus's name, size, attributes
                          and language, and the path, size and SHA-256 of every other member
  README.txt              what the archive is (not imported)
  index/meta.json, index/docs.json, index/<attr>.npy, index/<attr>.lex.json for each attribute
                          in meta.json, index/ws.npy, index/sent.npy, index/doc_starts.npy
  schema.json, subcorpora.json, excluded.json      when the corpus has them
  coding/<project id>.json                         the coding projects

Left out: the inverted index (<attr>.inv.npy, <attr>.invoff.npy), which is computed from the
columns again on import, and what a build keeps beside the index without reading it (the pages
of a corpus built from the web, the documents of a corpus built from a table).

Import checks, before anything is written
  - the manifest exists and its archive_format and index_format are not newer than this app reads
    (an older app refuses an archive it cannot read, with a message to update it);
  - every member's name is a relative path that matches the layout above: no absolute path, drive
    letter, backslash, `..` or empty component (zip slip), no symbolic link, no encrypted member,
    no duplicate, nothing outside the manifest, and every file of the manifest present;
  - the sizes in the manifest add up to less than the free disk space.
While extracting, a member stops being read at its declared size (a zip bomb cannot fill the
disk); its size and SHA-256 must then match the manifest. Last, the index itself is checked
(validate_index): array types and lengths, lexicon ids within the lexicons, document boundaries.
Arrays are read with numpy's allow_pickle=False: an archive cannot run code.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import stat
import time
import zipfile
import zlib
from pathlib import Path, PurePosixPath
from typing import BinaryIO, Callable

import numpy as np

ARCHIVE_FORMAT = 1          # layout of the archive
INDEX_FORMAT = 1            # meta.json "format" read by app/corpus.py
MANIFEST = "lexidion.json"
LEGACY_MANIFEST = "corpus-workbench.json"   # written by the app before it was renamed (<= 1.3.1)
README = "README.txt"
CORPUS_FILES = ("schema.json", "subcorpora.json", "excluded.json")
CORE_ATTRS = ("word", "lc", "lemma", "tag", "pos")
MEMBER_RX = re.compile(r"^(index/[A-Za-z0-9_][A-Za-z0-9_.-]*\.(npy|json)"
                       r"|schema\.json|subcorpora\.json|excluded\.json"
                       r"|coding/[a-z0-9]{6,16}\.json)$")
ATTR_RX = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
WINDOWS_DEVICES = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(10)), *(f"lpt{i}" for i in range(10))}
CHUNK = 1 << 20
DISK_MARGIN = 64 << 20       # keep this much free after the import


class ArchiveError(ValueError):
    """The archive cannot be imported (the message says why)."""


# ------------------------------------------------------------------------------------ export
def corpus_members(corpus_dir: Path) -> list[tuple[str, Path]]:
    """(name in the archive, file) for every file an archive of the corpus holds."""
    d = Path(corpus_dir)
    idx = d / "index"
    meta = json.loads((idx / "meta.json").read_text(encoding="utf-8"))
    names = ["meta.json", "docs.json", "ws.npy", "sent.npy", "doc_starts.npy"]
    for a in meta["attrs"]:
        names += [f"{a}.npy", f"{a}.lex.json"]
    out = [(f"index/{n}", idx / n) for n in names]
    out += [(n, d / n) for n in CORPUS_FILES if (d / n).is_file()]
    if (d / "coding").is_dir():
        out += [(f"coding/{p.name}", p) for p in sorted((d / "coding").glob("*.json"))
                if MEMBER_RX.match(f"coding/{p.name}")]
    missing = [n for n, p in out if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"The corpus is incomplete: {', '.join(missing)} missing")
    return out


def _zip_time(path: Path):
    t = time.localtime(path.stat().st_mtime)[:6]
    return t if t[0] >= 1980 else (1980, 1, 1, 0, 0, 0)


def write_archive(corpus_dir: Path, fh: BinaryIO, log: Callable[[str], None] | None = None) -> dict:
    """Write the archive of the corpus in corpus_dir (the folder holding index/) to the binary file
    fh; return the manifest."""
    from . import __version__
    members = corpus_members(corpus_dir)
    meta = json.loads((Path(corpus_dir) / "index" / "meta.json").read_text(encoding="utf-8"))
    files = []
    total = sum(p.stat().st_size for _, p in members)
    done = 0
    with zipfile.ZipFile(fh, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for name, path in members:
            info = zipfile.ZipInfo(name, date_time=_zip_time(path))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.file_size = path.stat().st_size      # lets zipfile choose ZIP64 for large members
            h = hashlib.sha256()
            size = 0
            with open(path, "rb") as src, z.open(info, "w") as dst:
                while chunk := src.read(CHUNK):
                    h.update(chunk)
                    dst.write(chunk)
                    size += len(chunk)
            files.append({"path": name, "size": size, "sha256": h.hexdigest()})
            done += size
            if log:
                log(f"PROGRESS {done}/{total} bytes")
        manifest = {
            "archive_format": ARCHIVE_FORMAT,
            "index_format": int(meta.get("format", 1)),
            "app": "Lexidion Lab",
            "app_version": __version__,
            "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "corpus": {"id": Path(corpus_dir).name, "name": meta.get("name"), "n_tokens": meta.get("n_tokens"),
                       "n_docs": meta.get("n_docs"), "n_sentences": meta.get("n_sentences"),
                       "attrs": meta.get("attrs"), "language": meta.get("language"),
                       "built": meta.get("built")},
            "files": files,
        }
        z.writestr(MANIFEST, json.dumps(manifest, indent=1, ensure_ascii=False))
        z.writestr(README, readme(manifest))
    return manifest


def readme(manifest: dict) -> str:
    c = manifest["corpus"]
    return (f"Lexidion Lab archive of the corpus \"{c['name']}\" ({c['n_tokens']:,} tokens, "
            f"{c['n_docs']:,} documents), written by Lexidion Lab {manifest['app_version']} on "
            f"{manifest['created']}.\n\n"
            "To use it, open Lexidion Lab, go to the Corpora page, choose \"From an archive\" "
            "and select this .zip file. Do not unpack it or change it: the import checks every file "
            "against lexidion.json.\n\n"
            "Contents: index/ holds the corpus (tokens and their annotation as numpy arrays, the "
            "lexicons and the documents' metadata as JSON); schema.json, subcorpora.json and "
            "excluded.json hold the metadata schema, the subcorpora and the excluded documents; "
            "coding/ holds the coding projects.\n")


# ------------------------------------------------------------------------------------ checks
def _check_name(name: str) -> str | None:
    """Why a member name is refused, or None."""
    if not name or "\\" in name or "\x00" in name or name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        return "an absolute or Windows path"
    parts = name.split("/")
    if any(p in ("", ".", "..") for p in parts):
        return "a path with an empty, . or .. component"
    if name in (MANIFEST, LEGACY_MANIFEST, README):
        return None
    if parts[-1].split(".")[0].lower() in WINDOWS_DEVICES:
        return "a name Windows reserves for a device"
    if not MEMBER_RX.match(name):
        return "a file that is not part of a corpus archive"
    return None


def read_manifest(z: zipfile.ZipFile) -> dict:
    names = set(z.namelist())
    name = next((n for n in (MANIFEST, LEGACY_MANIFEST) if n in names), None)
    if name is None:
        raise ArchiveError(f"Not a Lexidion Lab archive: {MANIFEST} is missing") from None
    info = z.getinfo(name)
    if info.file_size > 16 << 20:
        raise ArchiveError(f"{name} is too large")
    try:
        m = json.loads(z.read(name).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as ex:
        raise ArchiveError(f"{name} is not valid JSON ({ex})") from None
    if not isinstance(m, dict):
        raise ArchiveError(f"{name} is not a JSON object")
    for key, have in (("archive_format", ARCHIVE_FORMAT), ("index_format", INDEX_FORMAT)):
        v = m.get(key)
        if not isinstance(v, int) or isinstance(v, bool) or v < 1:
            raise ArchiveError(f"{name}: {key} is missing or not a positive integer")
        if v > have:
            raise ArchiveError(f"This archive was written by Lexidion Lab {m.get('app_version', '(unknown)')} "
                               f"({key.replace('_', ' ')} {v}); this version reads {key.replace('_', ' ')} "
                               f"{have} only. Update Lexidion Lab to import it.")
    files = m.get("files")
    if not isinstance(files, list) or not files:
        raise ArchiveError(f"{name}: the list of files is missing")
    seen = set()
    for f in files:
        if not isinstance(f, dict) or not isinstance(f.get("path"), str):
            raise ArchiveError(f"{name}: a file entry has no path")
        p = f["path"]
        why = _check_name(p) or ("the manifest itself" if p in (MANIFEST, LEGACY_MANIFEST, README) else None)
        if why:
            raise ArchiveError(f"Refused: the manifest lists {p!r}, {why}")
        if p.lower() in seen:            # Windows file names ignore case
            raise ArchiveError(f"{name} lists {p} twice")
        seen.add(p.lower())
        if not isinstance(f.get("size"), int) or isinstance(f.get("size"), bool) or f["size"] < 0:
            raise ArchiveError(f"{name}: no valid size for {p}")
        if not isinstance(f.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", f["sha256"]):
            raise ArchiveError(f"{name}: no valid SHA-256 for {p}")
    if "index/meta.json" not in seen:
        raise ArchiveError("The archive holds no index (index/meta.json is missing)")
    corpus = m.get("corpus")
    m["corpus"] = corpus if isinstance(corpus, dict) else {}
    return m


def check_members(z: zipfile.ZipFile, manifest: dict) -> list[zipfile.ZipInfo]:
    """The members to extract, in the manifest's order, after the checks of the module docstring."""
    listed = {f["path"]: f for f in manifest["files"]}
    found: dict[str, zipfile.ZipInfo] = {}
    for info in z.infolist():
        name = info.filename
        if info.is_dir():
            if name.rstrip("/") in ("index", "coding"):
                continue
            raise ArchiveError(f"Refused: the archive holds an unexpected folder {name!r}")
        why = _check_name(name)
        if why:
            raise ArchiveError(f"Refused: the archive holds {name!r}, {why}")
        mode = info.external_attr >> 16
        if info.create_system == 3 and stat.S_ISLNK(mode):
            raise ArchiveError(f"Refused: {name} is a symbolic link")
        if info.flag_bits & 0x1:
            raise ArchiveError(f"Refused: {name} is encrypted")
        if name in found:
            raise ArchiveError(f"Refused: {name} appears twice in the archive")
        if name in (MANIFEST, LEGACY_MANIFEST, README):
            found[name] = info
            continue
        if name not in listed:
            raise ArchiveError(f"Refused: {name} is not listed in {MANIFEST}")
        if info.file_size != listed[name]["size"]:
            raise ArchiveError(f"{name}: its size in the archive ({info.file_size:,} bytes) differs from the "
                               f"manifest's ({listed[name]['size']:,})")
        found[name] = info
    missing = [p for p in listed if p not in found]
    if missing:
        raise ArchiveError(f"The archive is incomplete: {', '.join(missing[:5])} missing")
    return [found[p] for p in listed]


def inspect_archive(path: Path) -> dict:
    """What an archive holds and whether this app can import it, without extracting anything."""
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"File not found: {path}")
    if not zipfile.is_zipfile(path):
        raise ArchiveError(f"{path.name} is not a zip file")
    with zipfile.ZipFile(path) as z:
        m = read_manifest(z)
        check_members(z, m)
    names = [f["path"] for f in m["files"]]
    c = m["corpus"]
    return {"name": c.get("name"), "id": c.get("id"), "n_tokens": c.get("n_tokens"), "n_docs": c.get("n_docs"),
            "attrs": c.get("attrs"), "language": c.get("language"), "built": c.get("built"),
            "app_version": m.get("app_version"), "created": m.get("created"),
            "archive_format": m["archive_format"], "index_format": m["index_format"],
            "bytes": sum(f["size"] for f in m["files"]),
            "subcorpora": "subcorpora.json" in names, "schema": "schema.json" in names,
            "excluded": "excluded.json" in names,
            "coding_projects": sum(1 for n in names if n.startswith("coding/"))}


def _load_json(path: Path, kind: type, what: str):
    try:
        v = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as ex:
        raise ArchiveError(f"{what} is not valid JSON ({ex})") from None
    if not isinstance(v, kind):
        raise ArchiveError(f"{what} is not a JSON {'list' if kind is list else 'object'}")
    return v


def _array(path: Path, what: str) -> np.ndarray:
    try:
        a = np.load(path, allow_pickle=False)    # not memory-mapped: Windows could not delete a refused file
    except (ValueError, OSError, EOFError) as ex:
        raise ArchiveError(f"{what} is not a valid numpy array ({ex})") from None
    if a.ndim != 1 or a.dtype.kind not in "iu":
        raise ArchiveError(f"{what}: expected a one-dimensional integer array, found {a.dtype} {a.shape}")
    return a


def validate_index(idx: Path) -> dict:
    """Check an index folder the way app/corpus.py will read it; return its meta.json."""
    idx = Path(idx)
    meta = _load_json(idx / "meta.json", dict, "index/meta.json")
    fmt = meta.get("format", 1)
    if not isinstance(fmt, int) or fmt > INDEX_FORMAT:
        raise ArchiveError(f"index/meta.json: index format {fmt!r} is not one this version reads")
    attrs = meta.get("attrs")
    if not isinstance(attrs, list) or not all(isinstance(a, str) and ATTR_RX.match(a) for a in attrs):
        raise ArchiveError("index/meta.json: attrs is not a list of attribute names")
    if len(set(attrs)) != len(attrs) or not set(CORE_ATTRS) <= set(attrs):
        raise ArchiveError(f"index/meta.json: attrs must hold {', '.join(CORE_ATTRS)} once each")
    n, n_docs = meta.get("n_tokens"), meta.get("n_docs")
    if not all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in (n, n_docs)):
        raise ArchiveError("index/meta.json: n_tokens and n_docs must be non-negative integers")
    for a in attrs:
        lex = _load_json(idx / f"{a}.lex.json", list, f"index/{a}.lex.json")
        if not all(isinstance(s, str) for s in lex):
            raise ArchiveError(f"index/{a}.lex.json is not a list of strings")
        col = _array(idx / f"{a}.npy", f"index/{a}.npy")
        if len(col) != n:
            raise ArchiveError(f"index/{a}.npy has {len(col):,} values for {n:,} tokens")
        if n and (int(col.min()) < 0 or int(col.max()) >= len(lex)):
            raise ArchiveError(f"index/{a}.npy refers to values missing from index/{a}.lex.json")
    ws = _array(idx / "ws.npy", "index/ws.npy")
    sent = _array(idx / "sent.npy", "index/sent.npy")
    starts = _array(idx / "doc_starts.npy", "index/doc_starts.npy")
    if len(ws) != n or len(sent) != n:
        raise ArchiveError("index/ws.npy and index/sent.npy must have one value per token")
    if n and (int(ws.min()) < 0 or int(ws.max()) > 2):
        raise ArchiveError("index/ws.npy holds values other than 0, 1 and 2")
    if n and (int(sent[0]) < 0 or bool(np.any(np.diff(sent) < 0))):
        raise ArchiveError("index/sent.npy is not a non-decreasing list of sentence numbers")
    if len(starts) != n_docs + 1 or (len(starts) and (int(starts[0]) != 0 or int(starts[-1]) != n)) \
            or bool(np.any(np.diff(starts) < 0)):
        raise ArchiveError("index/doc_starts.npy does not match the number of documents and tokens")
    docs = _load_json(idx / "docs.json", list, "index/docs.json")
    if len(docs) != n_docs or not all(isinstance(d, dict) for d in docs):
        raise ArchiveError(f"index/docs.json must hold {n_docs:,} documents' metadata")
    return meta


# ------------------------------------------------------------------------------------ import
def _remove(index_dir: Path, written: list[Path]):
    shutil.rmtree(index_dir, ignore_errors=True)
    for t in written:
        if not t.is_relative_to(index_dir):
            t.unlink(missing_ok=True)


def import_archive(archive: Path, index_dir: Path, corpus_files_dir: Path, name: str | None = None,
                   log: Callable[[str], None] | None = None) -> dict:
    """Extract a checked archive: the index into index_dir (created; must not exist or be empty),
    the schema, subcorpora, excluded documents and coding projects into corpus_files_dir. Set the
    corpus's name to `name` when given. Returns the index's meta.json. On error nothing written
    stays behind."""
    archive, index_dir, corpus_files_dir = Path(archive), Path(index_dir), Path(corpus_files_dir)
    log = log or (lambda m: None)
    if not zipfile.is_zipfile(archive):
        raise ArchiveError(f"{archive.name} is not a zip file")
    if index_dir.exists() and any(index_dir.iterdir()):
        raise ArchiveError(f"{index_dir} is not empty")
    with zipfile.ZipFile(archive) as z:
        m = read_manifest(z)
        members = check_members(z, m)
        listed = {f["path"]: f for f in m["files"]}
        total = sum(f["size"] for f in m["files"])
        index_dir.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(index_dir).free
        if total + DISK_MARGIN > free:
            shutil.rmtree(index_dir, ignore_errors=True)
            raise ArchiveError(f"Not enough disk space: the corpus needs {total / 2**20:,.0f} MiB, "
                               f"{free / 2**20:,.0f} MiB are free")
        log(f"Checking and extracting {len(members)} files ({total / 2**20:,.1f} MiB)")
        written: list[Path] = []
        try:
            done = 0
            for info in members:
                p = info.filename
                if p.startswith("index/"):
                    root, rel = index_dir, p[len("index/"):]
                else:
                    root, rel = corpus_files_dir, p
                target = root.joinpath(*PurePosixPath(rel).parts)
                if root.resolve() not in target.resolve().parents:      # cannot happen after MEMBER_RX
                    raise ArchiveError(f"Refused: {p} would be written outside the corpus folder")
                target.parent.mkdir(parents=True, exist_ok=True)
                want = listed[p]
                h, size = hashlib.sha256(), 0
                written.append(target)
                with z.open(info) as src, open(target, "wb") as dst:
                    while chunk := src.read(min(CHUNK, want["size"] - size + 1)):
                        size += len(chunk)
                        if size > want["size"]:
                            raise ArchiveError(f"{p} holds more data than the manifest says")
                        h.update(chunk)
                        dst.write(chunk)
                if size != want["size"]:
                    raise ArchiveError(f"{p} holds {size:,} bytes, the manifest says {want['size']:,}")
                if h.hexdigest() != want["sha256"]:
                    raise ArchiveError(f"{p} is damaged: its SHA-256 differs from the manifest's")
                done += size
                log(f"PROGRESS {done}/{total} bytes")
            meta = validate_index(index_dir)
            if meta.get("format", 1) != m["index_format"]:
                raise ArchiveError("index/meta.json's format differs from the manifest's index_format")
            for f in CORPUS_FILES:
                if (corpus_files_dir / f).exists():
                    _load_json(corpus_files_dir / f, list if f == "subcorpora.json" else dict, f)
            for f in sorted((corpus_files_dir / "coding").glob("*.json")) if (corpus_files_dir / "coding").is_dir() else []:
                _load_json(f, dict, f"coding/{f.name}")
        except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError) as ex:
            _remove(index_dir, written)
            raise ArchiveError(f"The archive is damaged or uses an unsupported compression ({ex})") from None
        except BaseException:
            _remove(index_dir, written)
            raise
    meta["archive"] = {"file": archive.name, "app_version": m.get("app_version"), "created": m.get("created"),
                       "name": meta.get("name"), "imported": time.strftime("%Y-%m-%d %H:%M")}
    if name:
        meta["name"] = name
    tmp = index_dir / "meta.json.tmp"
    tmp.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(index_dir / "meta.json")
    return meta
