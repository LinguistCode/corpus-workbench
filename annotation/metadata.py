"""Document metadata for imported corpora: file-name dates, folder levels and a CSV.

Same rules as build_corpus.py (kept separate so that the two scripts evolve independently):
a date in the file name gives `date` (YYYY-MM-DD) and `year`, sub-folder levels are named with
--folder-attr, and a CSV with a `file` column adds or overrides attributes.
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import PurePosixPath

DATE_RE = re.compile(r"(19\d{2}|20\d{2})[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])")
YEAR_RE = re.compile(r"(?<!\d)(19\d{2}|20\d{2})(?!\d)")


def load_metadata_csv(path) -> dict[str, dict]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows or "file" not in rows[0]:
        sys.exit(f"{path}: the CSV needs a header row with a `file` column")
    out = {}
    for r in rows:
        key = r.pop("file").strip()
        clean = {k.strip(): (v or "").strip() for k, v in r.items() if k}
        p = PurePosixPath(key.replace("\\", "/"))
        for variant in {key, p.name, p.stem}:
            out[variant] = clean
    return out


def enrich(meta: dict, folder_attr: str | None, csv_meta: dict) -> dict:
    """meta must hold `file` (a path with / separators). Returns meta with date/year,
    folder attributes and CSV columns added."""
    p = PurePosixPath(meta["file"].replace("\\", "/"))
    if folder_attr:
        names = [n.strip() for n in folder_attr.split(",") if n.strip()]
        for name, part in zip(names, p.parts[:-1]):
            meta.setdefault(name, part)
    if "date" not in meta:
        m = DATE_RE.search(p.stem)
        if m:
            meta["date"] = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
        elif "year" not in meta:
            y = YEAR_RE.search(p.stem)
            if y:
                meta["year"] = y.group(1)
    for key in (meta["file"], p.name, p.stem):
        if key in csv_meta:
            meta.update({k: v for k, v in csv_meta[key].items() if v != ""})
            break
    if meta.get("date") and DATE_RE.match(meta["date"]):
        meta["year"] = meta["date"][:4]
    return meta
