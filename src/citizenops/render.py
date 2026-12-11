"""Environment rendering: rewrite dev references (catalog.schema_dev) to the target environment, and find table references."""

from __future__ import annotations

import re
import unicodedata


def _part(name: str) -> str:
    return rf"(?:`{re.escape(name)}`|{re.escape(name)})"


def swap(text: str, src_catalog: str, src: str, dst_catalog: str, dst: str) -> str:
    """Rewrite src_catalog.src.x to dst_catalog.dst.x, and src.x to dst.x (fully qualified when the catalog changes).
    Works with or without backticks; other catalogs and schemas are left alone."""
    if (src_catalog, src) == (dst_catalog, dst):
        return text
    three = re.compile(rf"(?<![\w`.])(`?){re.escape(src_catalog)}\1\.(`?){re.escape(src)}\2(?![\w`])")
    text = three.sub(lambda m: f"{m.group(1)}{dst_catalog}{m.group(1)}.{m.group(2)}{dst}{m.group(2)}", text)
    two = re.compile(rf"(?<![\w`.])(`?){re.escape(src)}\1\.(?=[`\w])")
    prefix = "" if src_catalog == dst_catalog else "{q}" + dst_catalog + "{q}."
    return two.sub(lambda m: prefix.format(q=m.group(1)) + f"{m.group(1)}{dst}{m.group(1)}.", text)


def for_env(text: str, settings, stage: str) -> str:
    """The dev definition with its dev references pointing to the `stage` environment."""
    dev, tgt = settings.env("dev"), settings.env(stage)
    return swap(text, dev.catalog, dev.schema, tgt.catalog, tgt.schema)


def references(text: str, catalog: str, schema: str) -> list[str]:
    """Distinct catalog.schema.object (or schema.object) references to `schema` found in text."""
    pat = re.compile(rf"(?<![\w`.])(?:{_part(catalog)}\.)?`?{re.escape(schema)}`?\.`?(\w+)`?")
    return sorted({m.group(1) for m in pat.finditer(text)})


_NAME = r"(?:`[^`]+`|[A-Za-z_][\w]*)"
_FROM = re.compile(rf"\b(?:FROM|JOIN)\s+({_NAME}(?:\s*\.\s*{_NAME}){{0,2}})(?!\s*\()", re.I)
_CTE = re.compile(rf"(?:\bWITH|,)\s*({_NAME})\s+AS\s*\(", re.I)


def _strip(p: str) -> str:
    return p.strip().strip("`")


def sql_sources(query: str, catalog: str | None, schema: str | None) -> list[str]:
    """Tables and views read by a SQL query, fully qualified with the given defaults. CTE names are ignored."""
    q = re.sub(r"--[^\n]*", " ", query)
    q = re.sub(r"'(?:[^'\\]|\\.)*'", "''", q)
    ctes = {_strip(m.group(1)).lower() for m in _CTE.finditer(q)}
    out = []
    for m in _FROM.finditer(q):
        parts = [_strip(p) for p in re.split(r"\s*\.\s*(?=(?:`|[A-Za-z_]))", m.group(1))]
        if len(parts) == 1 and parts[0].lower() in ctes:
            continue
        if len(parts) == 1:
            parts = [catalog or "", schema or "", parts[0]]
        elif len(parts) == 2:
            parts = [catalog or "", *parts]
        name = ".".join(parts)
        if name not in out:
            out.append(name)
    return out


def slug(text: str, max_len: int = 60) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9]+", "_", t).strip("_")
    return (t or "asset")[:max_len].rstrip("_")
