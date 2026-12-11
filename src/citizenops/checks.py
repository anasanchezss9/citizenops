"""Before sending: the gate on the dev definition (nothing is deployed), and an AI fix for metric views that fail it.

The fix is proposed by the LLM of the installation, checked again on a scratch copy in the state schema, shown as a
diff, and only applied to dev when the owner accepts it (with the owner's identity). The previous YAML is kept for undo.
"""

from __future__ import annotations

import difflib
import json
import re
import uuid
from dataclasses import replace

import yaml

from . import i18n
from .assets import ADAPTERS
from .assets import metric_view as mv
from .assets.base import Ctx, _json
from .rules import Check
from .sql import lit
from .state import now

# Rules that only make sense once the asset left dev, or that are too slow before sending.
DEV_SKIP = {"no_dev_refs", "benchmark_accuracy"}


def check_dev(ctx: Ctx, asset_type: str, ref: str, files: dict[str, str] | None = None, name: str | None = None) -> dict:
    adapter = ADAPTERS[asset_type]
    if files is None:
        name, files = adapter.export(ctx, ref)
    rules = [r for r in (ctx.rules or ctx.state.rules()) if r["id"] not in DEV_SKIP]
    check = Check(adapter.TYPE, rules)
    extras = adapter.gate(replace(ctx, rules=rules), name, files, "dev", {"object_id": ref, "object_name": ref}, check) or {}
    passed, n_ok, n_total = check.summary()
    return {"type": asset_type, "ref": ref, "name": name, "passed": passed, "n_ok": n_ok, "n_total": n_total,
            "results": {"rules": check.results, **extras}, "checked_at": now()}


# --- AI fix for metric views --------------------------------------------------
FIX_PROMPT = """You fix Unity Catalog metric views (YAML version 1.1) so they pass the governance rules of a CI/CD pipeline.

Failed rules:
{failures}

Columns tagged as personal data (they can't appear in dimensions or measures): {pii}

Joins you may add (declared foreign keys of the source table): {fks}

Current YAML:
```yaml
{yaml}
```

Return the complete fixed metric view in one ```yaml``` block, then one JSON line {{"summary": "one sentence", "changes": ["..."]}}.
Keep the source and every measure; you may add a join only from the list above (name: <alias>, source: <table>,
"on": source.<column> = <alias>.<column>). Write descriptions (comment) and synonyms in {lang}, for business users.
Ratios use exactly this format block:
    format:
      type: percentage
      decimal_places:
        type: exact
        places: 1
Remove dimensions that expose personal data. Keep display_name on every field. Quote every comment and synonym with
single quotes."""


def _failures(check: dict) -> str:
    lines = []
    for r in check["results"]["rules"]:
        if r["ok"]:
            continue
        fix = i18n.rule_fix("en", mv.TYPE, r)
        lines.append(f"- {i18n.rule_name('en', mv.TYPE, r)}: {i18n.rule_detail('en', r)} How to fix: {fix}")
    return "\n".join(lines) or "- none"


def _context(ctx: Ctx, text: str) -> tuple[str, str]:
    y = yaml.safe_load(text) or {}
    src = str(y.get("source") or "").replace("`", "")
    parts = src.split(".")
    if len(parts) != 3:
        return "none", "none"
    cat, sch, tbl = parts
    pii_tags = next((r["params"].get("tags") for r in ctx.rules if r["asset_type"] == mv.TYPE and r["id"] == "pii"), "class.*")
    pii = [f"{r['table_name']}.{r['column_name']}" for r in ctx.sql(
        f"SELECT table_name, column_name FROM `{cat}`.information_schema.column_tags WHERE schema_name = {lit(sch)} "
        f"AND ({mv.pii_condition(pii_tags or 'class.*')})")]
    fks = [f"source.{r['col']} = {r['ref']}.{r['ref_col']}" for r in ctx.sql(f"""
        SELECT k.column_name AS col, concat(u.table_catalog, '.', u.table_schema, '.', u.table_name) AS ref, uk.column_name AS ref_col
        FROM `{cat}`.information_schema.referential_constraints rc
        JOIN `{cat}`.information_schema.key_column_usage k
          ON k.constraint_name = rc.constraint_name AND k.constraint_schema = rc.constraint_schema
        JOIN `{cat}`.information_schema.table_constraints u
          ON u.constraint_name = rc.unique_constraint_name AND u.constraint_schema = rc.unique_constraint_schema
        JOIN `{cat}`.information_schema.key_column_usage uk
          ON uk.constraint_name = rc.unique_constraint_name AND uk.constraint_schema = rc.unique_constraint_schema
        WHERE k.table_schema = {lit(sch)} AND k.table_name = {lit(tbl)}""")]
    return ", ".join(pii) or "none", "; ".join(fks) or "none"


def _ask(ctx: Ctx, prompt: str) -> str:
    from databricks.sdk.service.serving import ChatMessage, ChatMessageRole
    r = ctx.w.serving_endpoints.query(name=ctx.settings.llm_endpoint, max_tokens=6000, temperature=0,
                                      messages=[ChatMessage(role=ChatMessageRole.USER, content=prompt)])
    return r.choices[0].message.content


def _validate(before: str, after: str) -> None:
    a, b = yaml.safe_load(before) or {}, yaml.safe_load(after) or {}
    if not isinstance(b, dict) or not b.get("measures"):
        raise ValueError("the proposal is not a complete metric view")
    if a.get("source") != b.get("source"):
        raise ValueError("the proposal changed the source of the metric view")
    gone = {m["name"] for m in a.get("measures") or []} - {m["name"] for m in b["measures"]}
    if gone:
        raise ValueError("the proposal removed measures: " + ", ".join(sorted(gone)))


class _TextLoader(yaml.SafeLoader):
    """Keeps on/off/yes/no as text, so a join's `on` key does not turn into a boolean."""


_TextLoader.yaml_implicit_resolvers = {k: [(tag, rx) for tag, rx in v if tag != "tag:yaml.org,2002:bool"]
                                       for k, v in yaml.SafeLoader.yaml_implicit_resolvers.items()}


def _canonical(text: str) -> str:
    try:
        return yaml.safe_dump(yaml.load(text, Loader=_TextLoader), sort_keys=False, allow_unicode=True, width=10**6)
    except yaml.YAMLError:
        return text


def diff(before: str, after: str) -> list[list[str]]:
    """Line diff of the two YAMLs in the same layout, so quoting and line wrapping do not show up as changes."""
    a, b = _canonical(before).strip().splitlines(), _canonical(after).strip().splitlines()
    return [[x[0], x[2:]] for x in difflib.ndiff(a, b) if not x.startswith("?")]


def propose_fix(ctx: Ctx, ref: str, log=lambda m: None) -> dict:
    """Ask the LLM for a fixed YAML, re-run the gate on a scratch copy and return the proposal (nothing changes in dev)."""
    ctx = replace(ctx, rules=ctx.rules or ctx.state.rules())
    name, files = mv.export(ctx, ref)
    before = check_dev(ctx, mv.TYPE, ref, files, name)
    if before["passed"]:
        raise ValueError("ui.err.nothing_to_fix")
    text = files[mv.MAIN]
    pii, fks = _context(ctx, text)
    lang = {"en": "English", "pt": "Brazilian Portuguese", "es": "Spanish"}.get(ctx.settings.language, "English")
    prompt = FIX_PROMPT.format(failures=_failures(before), pii=pii, fks=fks, yaml=text.strip(), lang=lang)
    log(f"Asking {ctx.settings.llm_endpoint} for a fix")
    scratch = f"`{ctx.settings.catalog}`.`{ctx.settings.state_schema}`.`{name}__fix_{uuid.uuid4().hex[:6]}`"
    proposal, resp, m = "", "", None
    try:
        for attempt in range(3):
            resp = _ask(ctx, prompt)
            m = re.search(r"```ya?ml\s*(.*?)```", resp, re.S)
            try:
                if not m:
                    raise ValueError("the answer has no ```yaml``` block")
                proposal = m.group(1).strip() + "\n"
                _validate(text, proposal)
                ctx.sql(f"CREATE OR REPLACE VIEW {scratch} WITH METRICS LANGUAGE YAML AS $$\n{proposal}$$")
                break
            except Exception as exc:  # noqa: BLE001
                if attempt == 2:
                    raise RuntimeError(f"The model did not return a valid metric view: {str(exc)[:300]}") from None
                log(f"Invalid proposal ({str(exc).splitlines()[0][:160]}); asking again")
                prompt += (f"\n\nYour previous answer was rejected: {str(exc)[:600]}\n"
                           "Answer again with the complete metric view, quoting every text with single quotes.")
        try:
            extra = _json(resp[m.end():])
        except Exception:  # noqa: BLE001
            extra = {}
        log("Checking the proposal on a scratch copy")
        after = check_dev(ctx, mv.TYPE, scratch, {**files, mv.MAIN: proposal}, name)
    finally:
        try:
            ctx.sql(f"DROP VIEW IF EXISTS {scratch}")
        except Exception:  # noqa: BLE001
            pass
    return {"ref": ref, "name": name, "status": "ready", "model": ctx.settings.llm_endpoint, "proposed_at": now(),
            "summary": extra.get("summary") or "", "changes": extra.get("changes") or [],
            "before_yaml": text, "yaml": proposal, "diff": diff(text, proposal),
            "before": {k: before[k] for k in ("n_ok", "n_total")}, "after": {k: after[k] for k in ("n_ok", "n_total", "passed", "results")}}


def apply_fix(ctx: Ctx, ref: str, text: str) -> str:
    """CREATE OR REPLACE the dev metric view with `text`; returns the YAML it had before."""
    name, files = mv.export(ctx, ref)
    ctx.sql(f"CREATE OR REPLACE VIEW {ref} WITH METRICS LANGUAGE YAML AS $$\n{text}$$")
    return files[mv.MAIN]


def to_json(d: dict) -> str:
    return json.dumps(d, ensure_ascii=False, default=str)
