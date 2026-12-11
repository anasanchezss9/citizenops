"""Unity Catalog metric views: export the YAML from dev, CREATE OR REPLACE in the target schema, gate, certify with tags."""

from __future__ import annotations

import json
import re
import time

import yaml

from .. import render
from ..rules import Check
from ..sql import lit
from .base import Ctx, ai_rules, asset_key, check_dependencies, short_error

TYPE = "metric_view"
FOLDER = "metric_views"
MAIN = "metric_view.yaml"


def list_dev(ctx: Ctx) -> list[dict]:
    dev = ctx.settings.env("dev")
    rows = ctx.sql(f"SELECT table_name, comment, table_owner, last_altered FROM `{dev.catalog}`.information_schema.tables "
                   f"WHERE table_schema = {lit(dev.schema)} AND table_type = 'METRIC_VIEW' ORDER BY last_altered DESC")
    return [{"type": TYPE, "name": r["table_name"], "ref": dev.fq(r["table_name"]), "title": r["table_name"],
             "description": r["comment"] or "", "owner": r["table_owner"], "updated": r["last_altered"],
             "url": f"{ctx.host}/explore/data/{dev.catalog}/{dev.schema}/{r['table_name']}"} for r in rows]


def export(ctx: Ctx, ref: str) -> tuple[str, dict[str, str]]:
    meta = json.loads(next(iter(ctx.sql(f"DESCRIBE TABLE EXTENDED {ref} AS JSON")[0].values())))
    text = meta["view_text"]
    y = yaml.safe_load(text) or {}
    name = ref.split(".")[-1].strip("`")
    asset = {"type": TYPE, "name": name, "title": name, "description": y.get("comment") or "", "dev_ref": ref,
             "owner": meta.get("owner") or ""}
    return name, {"asset.json": json.dumps(asset, ensure_ascii=False, indent=2) + "\n", MAIN: text.rstrip() + "\n"}


def rendered(ctx: Ctx, files: dict[str, str], stage: str) -> str:
    return render.for_env(files[MAIN], ctx.settings, stage)


def deploy(ctx: Ctx, name: str, files: dict[str, str], stage: str, sha: str = "") -> dict:
    fq = ctx.settings.env(stage).fq(name)
    ctx.sql(f"CREATE OR REPLACE VIEW {fq} WITH METRICS LANGUAGE YAML AS $$\n{rendered(ctx, files, stage)}$$")
    ctx.log(f"$ CREATE OR REPLACE VIEW {fq} WITH METRICS LANGUAGE YAML")
    ctx.state.save_deployment(asset_key(FOLDER, name), stage, fq, fq, sha)
    return {"object_id": fq, "object_name": fq, "url": f"{ctx.host}/explore/data/{fq.replace('.', '/')}"}


# --- gate -------------------------------------------------------------------
def pii_condition(tags: str) -> str:
    """SQL filter on column_tags for "class.*, sensitivity=pii": key patterns with *, optionally key=value."""
    parts = []
    for item in filter(None, (x.strip() for x in str(tags).split(","))):
        key, _, val = item.partition("=")
        k = f"tag_name LIKE {lit(key.strip().replace('*', '%'))}" if "*" in key else f"tag_name = {lit(key.strip())}"
        parts.append(f"({k} AND tag_value = {lit(val.strip())})" if val else f"({k})")
    return " OR ".join(parts) or "false"


def _fields(y: dict):
    for kind, key in (("dimension", "dimensions"), ("measure", "measures")):
        for c in y.get(key) or []:
            yield kind, c


def _label(c: dict) -> str:
    return c.get("display_name") or c["name"]


def _is_ratio(expr: str) -> bool:
    return "/" in expr or "try_divide" in expr.lower()


def _aliases(y: dict) -> dict:
    a = {"source": y["source"]}
    for j in y.get("joins") or []:
        a[j["name"]] = j["source"]
    return a


def _refs(expr: str, aliases: dict):
    for alias, col in re.findall(r"\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)\b", expr):
        if alias in aliases:
            yield aliases[alias], col.lower()


def gate(ctx: Ctx, name: str, files: dict[str, str], stage: str, dep: dict, check: Check) -> dict:
    s = ctx.settings
    text = rendered(ctx, files, stage)
    y = yaml.safe_load(text) or {}
    fq = dep["object_name"]
    fields = list(_fields(y))

    pattern = check.param("naming", "pattern", "mv_[a-z0-9_]+")
    check.add("naming", re.fullmatch(pattern, name) is not None, "d.naming", name=name, pattern=pattern)

    desc = (y.get("comment") or "").strip()
    minimum = int(check.param("description", "min_chars", 30))
    check.add("description", len(desc) >= minimum, "d.description", n=len(desc), min=minimum)

    no_desc = [_label(c) for _, c in fields if not (c.get("comment") or "").strip()]
    check.add("fields_described", not no_desc, "d.missing_descriptions" if no_desc else "d.all_described",
              n=len(no_desc), list=", ".join(no_desc))

    no_syn = [_label(c) for _, c in fields if not c.get("synonyms")]
    check.add("synonyms", not no_syn, "d.missing_synonyms" if no_syn else "d.all_synonyms", n=len(no_syn), list=", ".join(no_syn))

    ratios = [c for k, c in fields if k == "measure" and _is_ratio(c["expr"])]
    no_pct = [_label(c) for c in ratios if (c.get("format") or {}).get("type") != "percentage"]
    check.add("pct_format", not no_pct, "d.pct_format_missing" if no_pct else "d.pct_format_ok", n=len(ratios), list=", ".join(no_pct))

    aliases = _aliases(y)
    catalogs = sorted({t.split(".")[0].strip("`") for t in aliases.values() if t.count(".") == 2} or {s.catalog})
    if check.active("pii"):
        tags = check.param("pii", "tags", "class.*")
        cond = pii_condition(tags)
        pii = {(f"{c}.{r['schema_name']}.{r['table_name']}".lower(), r["column_name"].lower()) for c in catalogs for r in ctx.sql(
            f"SELECT schema_name, table_name, column_name FROM `{c}`.information_schema.column_tags WHERE {cond}")}
        exposed = sorted({f"{_label(c)} ({col})" for _, c in fields for tab, col in _refs(c["expr"], aliases) if (tab.lower(), col) in pii})
        check.add("pii", not exposed, "d.pii_exposed" if exposed else "d.no_pii", list=", ".join(exposed), tag=tags)

    check_dependencies(ctx, check, sorted(set(aliases.values())), stage)

    if check.active("fk_joins"):
        fks = {(r["tbl"].lower(), r["col"].lower(), r["ref"].lower()) for c in catalogs for r in ctx.sql(f"""
            SELECT concat(k.table_catalog, '.', k.table_schema, '.', k.table_name) AS tbl, k.column_name AS col,
                   concat(u.table_catalog, '.', u.table_schema, '.', u.table_name) AS ref
            FROM `{c}`.information_schema.referential_constraints rc
            JOIN `{c}`.information_schema.key_column_usage k
              ON k.constraint_name = rc.constraint_name AND k.constraint_schema = rc.constraint_schema
            JOIN `{c}`.information_schema.table_constraints u
              ON u.constraint_name = rc.unique_constraint_name AND u.constraint_schema = rc.unique_constraint_schema""")}
        no_fk = []
        for j in y.get("joins") or []:
            m = re.fullmatch(r"\s*source\.(\w+)\s*=\s*" + re.escape(j["name"]) + r"\.(\w+)\s*", j.get("on") or "")
            if not m or (aliases["source"].lower(), m.group(1).lower(), j["source"].lower()) not in fks:
                no_fk.append(j["name"])
        check.add("fk_joins", not no_fk, "d.joins_without_fk" if no_fk else "d.joins_fk",
                  n=len(y.get("joins") or []), list=", ".join(no_fk))

    values = []
    if check.active("execution") or check.active("plausible"):
        max_s = int(check.param("execution", "max_seconds", 15))
        dims = [c["name"] for c in y.get("dimensions") or []]
        errors, slow, odd, div0 = [], [], [], False
        measures = y.get("measures") or []
        for m in measures:
            t0 = time.time()
            try:
                total = ctx.sql(f"SELECT MEASURE(`{m['name']}`) AS v FROM {fq}")[0]["v"]
                if dims:
                    ctx.sql(f"SELECT `{dims[0]}`, MEASURE(`{m['name']}`) FROM {fq} GROUP BY ALL LIMIT 50")
                secs = round(time.time() - t0, 1)
                v = float(total) if total is not None else None
                pct = (m.get("format") or {}).get("type") == "percentage" or _is_ratio(m["expr"])
                plausible = v is not None and (0 <= v <= 1 if pct else v >= 0)
                values.append({"measure": _label(m), "value": v, "seconds": secs, "pct": pct, "plausible": plausible})
                if secs > max_s:
                    slow.append(_label(m))
                if not plausible:
                    odd.append(_label(m))
            except Exception as exc:  # noqa: BLE001
                div0 = div0 or "DIVIDE_BY_ZERO" in str(exc)
                errors.append(f"{_label(m)}: {short_error(exc)}")
        ok_n = len(measures) - len(errors)
        check.add("execution", not errors and not slow, "d.execution_fail" if errors or slow else "d.execution_ok",
                  fix="fix.metric_view.execution_div0" if div0 else None,
                  ok=ok_n, total=len(measures), max=max_s, slow=", ".join(slow), errors="; ".join(errors))
        check.add("plausible", not odd, "d.plausible_fail" if odd else "d.plausible_ok", list=", ".join(odd))

    check.results += ai_rules(ctx, TYPE, name, text)
    return {"values": values}


def certify(ctx: Ctx, name: str, files: dict[str, str], dep: dict, meta: dict, version: int) -> dict:
    s = ctx.settings
    fq = dep["object_name"]
    ctx.sql(f"GRANT SELECT ON TABLE {fq} TO `{s.consumers_group}`")
    ctx.log(f"$ GRANT SELECT ON TABLE {fq} TO `{s.consumers_group}`")
    tags = {"`system.certification_status`": "certified", "business_owner": meta.get("owner_email", ""),
            "business_area": meta.get("area", ""), "approved_by": meta.get("approved_by", ""),
            "citizenops_version": str(version)}
    for k, v in tags.items():
        if v:
            ctx.sql(f"SET TAG ON TABLE {fq} {k} = `{v.replace('`', '')}`")
            ctx.log(f"$ SET TAG ON TABLE {fq} {k} = {v}")
    y = yaml.safe_load(rendered(ctx, files, "prod")) or {}
    measures = [{"name": m["name"], "label": _label(m)} for m in y.get("measures") or []]
    return {"tags": {k.strip("`"): v for k, v in tags.items()}, "measures": measures, "description": y.get("comment") or ""}
