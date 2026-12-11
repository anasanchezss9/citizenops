"""AI/BI dashboards: export from the dev folder as a bundle, deploy and publish it with `bundle deploy`, gate."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from .. import bundle, render
from ..rules import Check
from .base import Ctx, ai_rules, asset_key, certification_tags, check_dependencies, short_error, tag_workspace_object

TYPE = "dashboard"
FOLDER = "dashboards"
DEF = "dashboard.lvdash.json"
MAIN = f"src/{DEF}"


def _norm_path(p: str) -> str:
    p = (p or "").rstrip("/")
    return p[len("/Workspace"):] if p.startswith("/Workspace/") else p


def _iso(ms) -> str:
    if not isinstance(ms, (int, float)):
        return ms or ""
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def list_dev(ctx: Ctx) -> list[dict]:
    folder = "/Workspace" + _norm_path(ctx.settings.env("dev").folder)
    r = ctx.api("GET", "/api/2.0/workspace/list", query={"path": folder}) or {}
    out = []
    for o in r.get("objects") or []:
        if o.get("object_type") != "DASHBOARD":
            continue
        title = o["path"].rsplit("/", 1)[-1].removesuffix(".lvdash.json")
        out.append({"type": TYPE, "name": render.slug(title), "ref": o["resource_id"], "title": title, "description": "",
                    "owner": "", "updated": _iso(o.get("modified_at")), "url": f"{ctx.host}/sql/dashboardsv3/{o['resource_id']}"})
    return out


def export(ctx: Ctx, ref: str) -> tuple[str, dict[str, str]]:
    d = ctx.api("GET", f"/api/2.0/lakeview/dashboards/{ref}")
    dash = json.loads(d.get("serialized_dashboard") or "{}")
    name = render.slug(d["display_name"])
    asset = {"type": TYPE, "name": name, "title": d["display_name"], "description": "",
             "warehouse_id": d.get("warehouse_id") or "", "dev_ref": ref}
    s = ctx.settings
    files = bundle.scaffold(s, TYPE, name, d["display_name"], "", DEF, json.dumps(dash, ensure_ascii=False, indent=2) + "\n",
                            lambda t, env: json.dumps(for_env(json.loads(t), s, env), ensure_ascii=False, indent=2) + "\n")
    return name, {"asset.json": json.dumps(asset, ensure_ascii=False, indent=2) + "\n", **files}


def for_env(dash: dict, s, stage: str) -> dict:
    """Queries and the default catalog/schema of each dataset pointed from dev to `stage`."""
    dev, tgt = s.env("dev"), s.env(stage)
    dash = json.loads(render.for_env(json.dumps(dash, ensure_ascii=False), s, stage))
    for ds in dash.get("datasets") or []:
        if ds.get("schema") == dev.schema and ds.get("catalog", dev.catalog) == dev.catalog:
            ds["catalog"], ds["schema"] = tgt.catalog, tgt.schema
    return dash


def rendered(ctx: Ctx, files: dict[str, str], stage: str) -> dict:
    if stage == "dev":
        return json.loads(files[MAIN])
    committed = files.get(f"targets/{stage}/{DEF}")
    return json.loads(committed) if committed else for_env(json.loads(files[MAIN]), ctx.settings, stage)


def _query(ds: dict) -> str:
    return "".join(ds.get("queryLines") or []) or ds.get("query") or ""


def _sources(dash: dict) -> list[str]:
    out = []
    for ds in dash.get("datasets") or []:
        names = [ds["asset_name"]] if ds.get("asset_name") else render.sql_sources(_query(ds), ds.get("catalog"), ds.get("schema"))
        out += [n for n in names if n not in out]
    return out


def deploy(ctx: Ctx, name: str, files: dict[str, str], stage: str, sha: str = "") -> dict:
    asset = json.loads(files["asset.json"])
    title = asset["title"] + ctx.settings.env(stage).suffix
    files = {**files, f"targets/{stage}/{DEF}": json.dumps(rendered(ctx, files, stage), ensure_ascii=False, indent=2)}
    did = bundle.deploy(ctx, TYPE, files, stage)["id"]
    ctx.state.save_deployment(asset_key(FOLDER, name), stage, did, title, sha)
    return {"object_id": did, "object_name": title, "url": f"{ctx.host}/sql/dashboardsv3/{did}/published"}


def gate(ctx: Ctx, name: str, files: dict[str, str], stage: str, dep: dict, check: Check) -> dict:
    s = ctx.settings
    asset = json.loads(files["asset.json"])
    dash = rendered(ctx, files, stage)
    datasets = dash.get("datasets") or []

    dev = s.env("dev")
    leftovers = []
    if stage != "dev":
        leftovers = render.references(json.dumps(dash), dev.catalog, dev.schema)
        leftovers += [ds.get("displayName") or ds["name"] for ds in datasets
                      if ds.get("schema") == dev.schema and ds.get("catalog", dev.catalog) == dev.catalog]
    check.add("no_dev_refs", not leftovers, "d.dev_refs" if leftovers else "d.no_dev_refs", list=", ".join(leftovers))

    check_dependencies(ctx, check, _sources(dash), stage)

    names = {ds["name"] for ds in datasets}
    unbound, widgets = [], 0
    for page in dash.get("pages") or []:
        for item in page.get("layout") or []:
            wd = item.get("widget") or {}
            for q in wd.get("queries") or []:
                widgets += 1
                ds = (q.get("query") or {}).get("datasetName")
                if ds and ds not in names:
                    unbound.append(f"{wd.get('name', '?')} → {ds}")
    check.add("widgets_bound", not unbound, "d.widgets_unbound" if unbound else "d.widgets_ok", n=widgets, list=", ".join(unbound))

    values = []
    if check.active("queries_run"):
        max_s = int(check.param("queries_run", "max_seconds", 20))
        errors, ran, skipped = [], 0, 0
        for ds in datasets:
            label = ds.get("displayName") or ds["name"]
            q = _query(ds)
            if ds.get("asset_name"):
                stmt = f"DESCRIBE TABLE {ds['asset_name']}"
            elif re.search(r"(?<![:\w]):[A-Za-z_]\w*", q):
                skipped += 1
                continue
            else:
                stmt = f"SELECT * FROM ({q.rstrip().rstrip(';')}) LIMIT 1"
            try:
                _, secs = ctx.sql.timed(stmt, catalog=ds.get("catalog") or None, schema=ds.get("schema") or None)
                values.append({"dataset": label, "seconds": secs})
                if secs > max_s:
                    errors.append(f"{label}: {secs} s")
                else:
                    ran += 1
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{label}: {short_error(exc)}")
        check.add("queries_run", not errors, "d.queries_fail" if errors else "d.queries_ok",
                  ok=ran, total=len(datasets) - skipped, errors="; ".join(errors), max=max_s)

    check.results += ai_rules(ctx, TYPE, asset["title"], json.dumps(dash, ensure_ascii=False))
    return {"values": values}


def certify(ctx: Ctx, name: str, files: dict[str, str], dep: dict, meta: dict, version: int) -> dict:
    s = ctx.settings
    ctx.api("PATCH", f"/api/2.0/permissions/dashboards/{dep['object_id']}", body={
        "access_control_list": [{"group_name": s.consumers_workspace_group, "permission_level": "CAN_RUN"}]})
    ctx.log(f"Granted CAN_RUN on dashboard {dep['object_id']} to {s.consumers_workspace_group}")
    tags = certification_tags(meta, version)
    tag_workspace_object(ctx, "dashboards", dep["object_id"], tags)
    return {"tags": tags, "description": "", "sources": _sources(rendered(ctx, files, "prod"))}
