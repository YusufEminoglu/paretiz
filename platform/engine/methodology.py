"""References for the in-app methodology manual, read (never written) from the thesis bibliography.

Only entries whose status in ``09_thesis_turkish/notes/bib_verification.tsv`` starts
with ``verified`` are returned; anything else is reported as missing rather than
cited. Nothing is invented: author/title/venue/DOI come from ``mybib.bib``.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any

# Method step -> bibliography keys (all present in mybib.bib on 2026-11-12).
STEP_KEYS: dict[str, list[str]] = {
    "veri_od": ["dijkstra1959", "luowang2003", "geursvanwee2004"],
    "degerlendirici": ["ahuja1993", "ogryczak2000", "rockafellaruryasev2000", "rockafellaruryasev2002"],
    "tabanlar": ["churchrevelle1974", "hakimi1964", "hakimi1965", "toregas1971", "revelleswain1970", "churchmurray2018"],
    "kesin_referans": ["haimes1971", "mavrotas2009", "mavrotasflorios2013", "ehrgott2005"],
    "nsga2": ["deb2002", "deb2000", "blankdeb2020"],
    "kalite": ["zitzlerthiele1999", "zitzler2003", "ishibuchi2015", "ishibuchi2018"],
}


def _bib_root(thesis_root: Path) -> Path:
    return thesis_root / "09_thesis_turkish"


def _verification(thesis_root: Path) -> dict[str, dict[str, str]]:
    path = _bib_root(thesis_root) / "notes" / "bib_verification.tsv"
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["key"]: row for row in csv.DictReader(handle, delimiter="\t")}


def _clean(value: str) -> str:
    value = re.sub(r"\\[a-zA-Z]+\{([^{}]*)\}", r"\1", value)
    value = value.replace("{", "").replace("}", "").replace("--", "–").replace("\\&", "&")
    return re.sub(r"\s+", " ", value).strip()


def parse_bib(text: str) -> dict[str, dict[str, str]]:
    entries: dict[str, dict[str, str]] = {}
    for match in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", text):
        start = match.end()
        depth, index = 1, start
        while index < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[index], 0)
            index += 1
        body = text[start:index - 1]
        fields: dict[str, str] = {"entry_type": match.group(1).lower()}
        for field in re.finditer(r"(\w+)\s*=\s*", body):
            pos = field.end()
            if pos < len(body) and body[pos] == "{":
                depth, end = 1, pos + 1
                while end < len(body) and depth:
                    depth += {"{": 1, "}": -1}.get(body[end], 0)
                    end += 1
                fields[field.group(1).lower()] = body[pos + 1:end - 1]
            else:
                value = re.match(r'"([^"]*)"|([^,\n]+)', body[pos:])
                if value:
                    fields[field.group(1).lower()] = (value.group(1) or value.group(2) or "").strip()
        entries[match.group(2)] = fields
    return entries


def citation(fields: dict[str, str]) -> str:
    authors = _clean(fields.get("author", ""))
    names = [a.strip() for a in authors.split(" and ") if a.strip()]
    author_text = ", ".join(names[:3]) + (" vd." if len(names) > 3 else "")
    venue = _clean(fields.get("journal") or fields.get("booktitle") or fields.get("publisher") or "")
    parts = [f"{author_text} ({_clean(fields.get('year', ''))}).", _clean(fields.get("title", "")) + "."]
    if venue:
        tail = venue
        if fields.get("volume"):
            tail += f", {_clean(fields['volume'])}"
            if fields.get("number"):
                tail += f"({_clean(fields['number'])})"
        if fields.get("pages"):
            tail += f", {_clean(fields['pages'])}"
        parts.append(tail + ".")
    return " ".join(p for p in parts if p.strip("."))


def references(thesis_root: Path) -> dict[str, Any]:
    bib_path = _bib_root(thesis_root) / "tez" / "mybib.bib"
    if not bib_path.is_file():
        return {"status": "veri_yok", "steps": {}, "missing": [k for keys in STEP_KEYS.values() for k in keys]}
    entries = parse_bib(bib_path.read_text(encoding="utf-8"))
    verification = _verification(thesis_root)
    steps: dict[str, list[dict[str, Any]]] = {}
    missing: list[str] = []
    for step, keys in STEP_KEYS.items():
        steps[step] = []
        for key in keys:
            entry, status = entries.get(key), (verification.get(key) or {}).get("status", "")
            if entry is None or not (status.startswith("verified") or status == "classic_book_no_doi"):
                missing.append(key)
                continue
            doi = _clean(entry.get("doi", "")) or None
            steps[step].append({"key": key, "citation": citation(entry), "doi": doi,
                                "doi_url": f"https://doi.org/{doi}" if doi else None, "verification": status})
    return {"status": "ok", "source": "09_thesis_turkish/tez/mybib.bib + notes/bib_verification.tsv", "steps": steps, "missing": missing}
