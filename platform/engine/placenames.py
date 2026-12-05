"""Turkish display names for places in server-generated outputs (``engine.placenames``).

The analysis keys are ASCII upper case (``ilce_key`` "KARSIYAKA", ``unit_id``
"BUCA|INONU"). The real Turkish spellings come from the source mahalle layer
copied for Paper 01 (``data/paper01/a01_fur_mahalle.parquet``, column
``mahalle_src``, e.g. "İNÖNÜ", "AŞIK VEYSEL"); they are title-cased with Turkish
dotted/dotless i rules ("İnönü", "Aşık Veysel"). District names use the fixed
table of the 11 FUR districts. Anything not found falls back to ``tr_title`` of
the key, so a name is never invented and never left blank.
"""

from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any

DISTRICTS = {"BALCOVA": "Balçova", "BAYRAKLI": "Bayraklı", "BORNOVA": "Bornova", "BUCA": "Buca", "CIGLI": "Çiğli",
             "GAZIEMIR": "Gaziemir", "GUZELBAHCE": "Güzelbahçe", "KARABAGLAR": "Karabağlar", "KARSIYAKA": "Karşıyaka",
             "KONAK": "Konak", "NARLIDERE": "Narlıdere"}
SOURCE_REL = Path("data") / "paper01" / "a01_fur_mahalle.parquet"
THESIS_REL = Path("03_data_repository") / "02_interim" / "paper01" / "a01_fur_mahalle.parquet"
PLATFORM_ROOT = Path(__file__).resolve().parents[1]

_lock = threading.Lock()
_table: dict[str, Any] | None = None


def tr_title(text: Any) -> str:
    """'YÜZBAŞI ŞERAFETTİN' → 'Yüzbaşı Şerafettin', '1.KADRİYE' → '1. Kadriye' (Turkish dotted/dotless i)."""
    s = re.sub(r"\.(?=\S)", ". ", str(text or "").strip())
    if not s:
        return ""
    low = s.replace("I", "ı").replace("İ", "i").lower()

    def up(m: Any) -> str:
        ch = m.group(2)
        return m.group(1) + ("İ" if ch == "i" else "I" if ch == "ı" else ch.upper())
    return re.sub(r"(^|[\s\-(/])(\w)", up, low)


def key_title(text: Any) -> str:
    """Title case for an ASCII analysis key ('YENI YER' → 'Yeni Yer'); Turkish text goes through ``tr_title``.

    ASCII keys have lost the dotted/dotless distinction, so mapping every 'I' to 'ı' would be wrong half the time.
    """
    raw = str(text or "").strip()
    if any(ch in raw for ch in "ÇĞİÖŞÜçğıöşü"):
        return tr_title(raw)
    s = re.sub(r"\.(?=\S)", ". ", raw)
    return re.sub(r"(^|[\s\-(/])(\w)", lambda m: m.group(1) + m.group(2).upper(), s.lower())


def _data_root() -> Path:
    """``PARETIZ_DATA_ROOT`` if set, else the repository checkout."""
    import os

    return Path(os.environ.get("PARETIZ_DATA_ROOT", "").strip() or PLATFORM_ROOT.parent).expanduser()


def _source_path() -> Path | None:
    for path in (PLATFORM_ROOT / SOURCE_REL, _data_root() / THESIS_REL):
        if path.is_file():
            return path
    return None


def table() -> dict[str, Any]:
    """unit_id → display name and (ilce_key, mahalle_key) → display name, read once."""
    global _table
    if _table is not None:
        return _table
    with _lock:
        if _table is None:
            by_unit: dict[str, str] = {}
            by_key: dict[tuple[str, str], str] = {}
            path = _source_path()
            n_turkish = 0
            if path is not None:
                try:
                    import pandas as pd

                    frame = pd.read_parquet(path, columns=["unit_id", "ilce_key", "mahalle_key", "mahalle_src"])
                    for r in frame.itertuples(index=False):
                        src = r.mahalle_src if isinstance(r.mahalle_src, str) and r.mahalle_src.strip() else r.mahalle_key
                        name = tr_title(src)
                        if any(ch in str(src) for ch in "ÇĞİÖŞÜçğıöşü"):
                            n_turkish += 1
                        by_unit[str(r.unit_id)] = name
                        by_key[(str(r.ilce_key).upper(), str(r.mahalle_key).upper())] = name
                except Exception:  # noqa: BLE001 - fall back to tr_title of the keys
                    by_unit, by_key = {}, {}
            _table = {"by_unit": by_unit, "by_key": by_key, "source": str(path) if path else None,
                      "n": len(by_unit), "n_turkish_spelled": n_turkish}
    return _table


def district_name(key: Any) -> str | None:
    """'KARSIYAKA' → 'Karşıyaka'; unknown keys are title-cased; empty → None."""
    if key is None or not str(key).strip():
        return None
    return DISTRICTS.get(str(key).strip().upper(), key_title(key))


def mahalle_name(unit_id: Any = None, mahalle_key: Any = None, ilce_key: Any = None) -> str | None:
    """Turkish display name of a mahalle from its ``unit_id`` ("ILCE|MAHALLE") or (ilce_key, mahalle_key)."""
    t = table()
    if unit_id is not None and str(unit_id).strip():
        uid = str(unit_id).strip()
        if uid in t["by_unit"]:
            return t["by_unit"][uid]
        if "|" in uid:
            head, tail = uid.split("|", 1)
            ilce_key = ilce_key or head
            mahalle_key = mahalle_key or tail
    if mahalle_key is None or not str(mahalle_key).strip():
        return None
    if ilce_key is not None:
        hit = t["by_key"].get((str(ilce_key).strip().upper(), str(mahalle_key).strip().upper()))
        if hit:
            return hit
    else:  # unique mahalle key across districts
        hits = {v for (i, m), v in t["by_key"].items() if m == str(mahalle_key).strip().upper()}
        if len(hits) == 1:
            return hits.pop()
    return key_title(mahalle_key)


def place_name(ilce_key: Any = None, unit_id: Any = None, mahalle_key: Any = None, sep: str = " · ") -> str:
    """'Buca · İnönü' (district and mahalle, whichever are known)."""
    parts = [district_name(ilce_key or (str(unit_id).split("|", 1)[0] if unit_id and "|" in str(unit_id) else None)),
             mahalle_name(unit_id, mahalle_key, ilce_key)]
    return sep.join(p for p in parts if p)


def source_info() -> dict[str, Any]:
    t = table()
    return {"source": t["source"], "mahalle": t["n"], "turkish_spelled": t["n_turkish_spelled"]}
