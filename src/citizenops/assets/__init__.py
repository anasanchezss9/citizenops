"""One adapter per asset type. Each module exposes TYPE, FOLDER, MAIN, list_dev, export, deploy, gate and certify."""

from __future__ import annotations

from . import dashboard, genie_space, metric_view

ADAPTERS = {m.TYPE: m for m in (metric_view, genie_space, dashboard)}
BY_FOLDER = {m.FOLDER: m for m in ADAPTERS.values()}


def split_key(key: str):
    """'genie_spaces/credit_agent' -> (adapter module, 'credit_agent')."""
    folder, _, name = key.strip("/").partition("/")
    if folder not in BY_FOLDER or not name:
        raise ValueError(f"Unknown asset '{key}': expected <{'|'.join(BY_FOLDER)}>/<name>")
    return BY_FOLDER[folder], name
