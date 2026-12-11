"""Governance rules per asset type and the result format shared by every gate.

A result is {"id", "ok", "kind", "detail": {"k": i18n key, "p": params} or text, "name"?, "fix"?}. Names and fixes of
fixed rules come from the i18n catalog (rule.<type>.<id>.name / .fix) unless the tech lead renamed them.
"""

from __future__ import annotations

ASSET_TYPES = ("metric_view", "genie_space", "dashboard")

# (id, active, params) in display order. The checks live in each adapter.
DEFAULTS: dict[str, list[tuple[str, bool, dict]]] = {
    "metric_view": [
        ("naming", True, {"pattern": "mv_[a-z0-9_]+"}),
        ("description", True, {"min_chars": 30}),
        ("fields_described", True, {}),
        ("synonyms", True, {}),
        ("pct_format", True, {}),
        ("pii", True, {"tags": "class.*"}),
        ("governed_sources", True, {}),
        ("fk_joins", True, {}),
        ("execution", True, {"max_seconds": 15}),
        ("plausible", True, {}),
    ],
    "genie_space": [
        ("description", True, {"min_chars": 30}),
        ("instructions", True, {}),
        ("sample_questions", True, {"min": 3}),
        ("sql_examples", True, {"min": 1}),
        ("benchmarks", True, {"min": 5}),
        ("no_dev_refs", True, {}),
        ("dependencies", True, {}),
        ("governed_sources", True, {}),
        ("tables_described", True, {}),
        ("iq_score", True, {"min": 7}),
        ("benchmark_accuracy", False, {"min_accuracy": 0.8}),
    ],
    "dashboard": [
        ("no_dev_refs", True, {}),
        ("dependencies", True, {}),
        ("governed_sources", True, {}),
        ("queries_run", True, {"max_seconds": 20}),
        ("widgets_bound", True, {}),
    ],
}

EXAMPLE_AI_RULE = {
    "asset_type": "all", "id": "ai_region", "kind": "ai", "active": True, "params": {},
    "name": "Sales and returns can be broken down by region",
    "criterion": "If the asset measures revenue, sales, margin or returns, it must let the user break the numbers down "
                 "by store region (a dimension, column, filter or example question with the region). For other subjects "
                 "the rule does not apply and passes.",
    "fix": "Add the store region (stores.region): regional managers compare every number by region.",
}


def defaults() -> list[dict]:
    out = []
    for t, rules in DEFAULTS.items():
        for i, (rid, active, params) in enumerate(rules):
            out.append({"asset_type": t, "id": rid, "kind": "fixed", "active": active, "params": dict(params),
                        "name": "", "criterion": "", "fix": "", "ord": i})
    out.append({**EXAMPLE_AI_RULE, "ord": 100})
    return out


def for_type(rules: list[dict], asset_type: str) -> list[dict]:
    return [r for r in rules if r["asset_type"] in (asset_type, "all")]


class Check:
    """Collects rule results for one asset, honouring which rules are on and their parameters."""

    def __init__(self, asset_type: str, rules: list[dict]):
        self.asset_type = asset_type
        self.cfg = {r["id"]: r for r in for_type(rules, asset_type) if r["kind"] == "fixed"}
        self.results: list[dict] = []

    def active(self, rid: str) -> bool:
        r = self.cfg.get(rid)
        return bool(r and r["active"])

    def param(self, rid: str, key: str, default=None):
        return (self.cfg.get(rid) or {}).get("params", {}).get(key, default)

    def add(self, rid: str, ok: bool, key: str, /, fix: str | None = None, **params) -> None:
        if not self.active(rid):
            return
        c = self.cfg[rid]
        r = {"id": rid, "ok": bool(ok), "kind": "fixed", "detail": {"k": key, "p": params}}
        if c.get("name"):
            r["name"] = c["name"]
        if not ok and c.get("fix"):
            r["fix"] = c["fix"]
        elif not ok and fix:
            r["fix"] = {"k": fix}
        self.results.append(r)

    def summary(self) -> tuple[bool, int, int]:
        ok = sum(1 for r in self.results if r["ok"])
        return ok == len(self.results), ok, len(self.results)
