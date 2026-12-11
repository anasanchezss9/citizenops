"""Message catalog shared by the app UI, the backend and the GitHub pull request summaries (en, pt, es)."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

LANGS = ("en", "pt", "es")
DIR = Path(__file__).with_name("locales")


@lru_cache(maxsize=None)
def catalog(lang: str) -> dict[str, str]:
    lang = lang if lang in LANGS else "en"
    base = json.loads((DIR / "en.json").read_text(encoding="utf-8"))
    if lang != "en":
        base.update(json.loads((DIR / f"{lang}.json").read_text(encoding="utf-8")))
    return base


OPTIONAL = re.compile(r"\[\[(.*?)\]\]", re.S)
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def t(lang: str, key: str, **params) -> str:
    """{name} placeholders; a [[...]] segment is dropped when a placeholder inside it is empty."""
    text = catalog(lang).get(key, key)
    text = OPTIONAL.sub(lambda m: m.group(1) if all(str(params.get(p, "")) for p in PLACEHOLDER.findall(m.group(1))) else "", text)
    return PLACEHOLDER.sub(lambda m: str(params.get(m.group(1), m.group(0))), text).strip()


def rule_name(lang: str, asset_type: str, r: dict) -> str:
    return r.get("name") or t(lang, f"rule.{asset_type}.{r['id']}.name")


def rule_detail(lang: str, r: dict) -> str:
    d = r.get("detail")
    return t(lang, d["k"], **d.get("p", {})) if isinstance(d, dict) else str(d or "")


def rule_fix(lang: str, asset_type: str, r: dict) -> str:
    f = r.get("fix")
    if isinstance(f, dict):
        return t(lang, f["k"])
    return f or t(lang, f"rule.{asset_type}.{r['id']}.fix")
