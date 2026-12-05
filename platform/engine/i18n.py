"""Single TR/EN string table shared by the API, the scorecard PDF and the browser.

The table lives in ``static/i18n.json`` so the browser (``paretiz-ui.js``) and the
server read the same file. Turkish is the default; English follows the academic
terms of the papers (unmet vulnerability-weighted demand, mean network cost per
served person, relative cost proxy, Pareto front, hypervolume). Placeholders use
``{name}``; a key missing in English falls back to Turkish, never to an empty string.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

STRINGS_PATH = Path(__file__).resolve().parents[1] / "static" / "i18n.json"
LANGS = ("tr", "en")
DEFAULT_LANG = "tr"


@lru_cache(maxsize=1)
def strings() -> dict[str, dict[str, str]]:
    data = json.loads(STRINGS_PATH.read_text(encoding="utf-8"))
    return {lang: data[lang] for lang in LANGS}


def normalize_lang(value: Any) -> str:
    text = str(value or "").strip().lower()[:2]
    return text if text in LANGS else DEFAULT_LANG


def t(lang: str, key: str, **params: Any) -> str:
    table = strings()
    text = table.get(normalize_lang(lang), {}).get(key)
    if text is None:
        text = table[DEFAULT_LANG].get(key, key)
    return text.format(**params) if params else text


def table(lang: str, prefix: str) -> dict[str, str]:
    """All ``prefix.<code>`` entries as ``{code: text}`` (e.g. gate, audit, instrument labels)."""
    dot = prefix + "."
    return {key[len(dot):]: value for key, value in strings()[normalize_lang(lang)].items() if key.startswith(dot)}
