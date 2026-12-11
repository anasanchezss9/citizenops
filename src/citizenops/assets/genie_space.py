"""Genie spaces: export serialized_space from the dev folder as a bundle, deploy it with `bundle deploy`, gate."""

from __future__ import annotations

import copy
import json
import time
from concurrent.futures import ThreadPoolExecutor

from .. import bundle, render
from ..iq_scan import scoring
from ..rules import Check
from ..sql import lit
from .base import Ctx, ai_rules, asset_key, certification_tags, check_dependencies, object_info, tag_workspace_object

TYPE = "genie_space"
FOLDER = "genie_spaces"
DEF = "space.json"
MAIN = f"src/{DEF}"


def _norm_path(p: str) -> str:
    p = (p or "").rstrip("/")
    return p[len("/Workspace"):] if p.startswith("/Workspace/") else p


def list_dev(ctx: Ctx) -> list[dict]:
    """Genie spaces don't show up in folder listings, so read the parent folder of each space."""
    spaces, token = [], None
    while True:
        q = {"page_size": 100, **({"page_token": token} if token else {})}
        r = ctx.api("GET", "/api/2.0/genie/spaces", query=q) or {}
        spaces += r.get("spaces") or []
        token = r.get("next_page_token")
        if not token or len(spaces) >= 1000:
            break
    dev = _norm_path(ctx.settings.env("dev").folder)

    def get(sp):
        try:
            return ctx.api("GET", f"/api/2.0/genie/spaces/{sp['space_id']}")
        except Exception:  # noqa: BLE001
            return {}

    with ThreadPoolExecutor(16) as ex:
        full = list(ex.map(get, spaces))
    return [{"type": TYPE, "name": render.slug(g["title"]), "ref": g["space_id"], "title": g["title"],
             "description": g.get("description") or "", "owner": "", "updated": g.get("update_time"),
             "url": f"{ctx.host}/genie/rooms/{g['space_id']}"}
            for g in full if g and _norm_path(g.get("parent_path", "")) == dev]


def export(ctx: Ctx, ref: str) -> tuple[str, dict[str, str]]:
    g = ctx.api("GET", f"/api/2.0/genie/spaces/{ref}", query={"include_serialized_space": "true"})
    space = json.loads(g.get("serialized_space") or "{}")
    if not space:
        raise PermissionError("serialized_space came back empty: CAN EDIT on the Genie space is required to export it.")
    name = render.slug(g["title"])
    asset = {"type": TYPE, "name": name, "title": g["title"], "description": g.get("description") or "",
             "warehouse_id": g.get("warehouse_id") or "", "dev_ref": ref}
    s = ctx.settings
    files = bundle.scaffold(s, TYPE, name, g["title"], asset["description"], DEF,
                            json.dumps(space, ensure_ascii=False, indent=2) + "\n", lambda t, env: render.for_env(t, s, env))
    return name, {"asset.json": json.dumps(asset, ensure_ascii=False, indent=2) + "\n", **files}


def rendered(ctx: Ctx, files: dict[str, str], stage: str) -> dict:
    if stage == "dev":
        return json.loads(files[MAIN])
    return json.loads(files.get(f"targets/{stage}/{DEF}") or render.for_env(files[MAIN], ctx.settings, stage))


def _sources(space: dict) -> list[str]:
    ds = space.get("data_sources") or {}
    return [t["identifier"] for key in ("tables", "metric_views") for t in ds.get(key) or []]


def deploy(ctx: Ctx, name: str, files: dict[str, str], stage: str, sha: str = "") -> dict:
    asset = json.loads(files["asset.json"])
    title = asset["title"] + ctx.settings.env(stage).suffix
    files = {**files, f"targets/{stage}/{DEF}": json.dumps(rendered(ctx, files, stage), ensure_ascii=False, indent=2)}
    sid = bundle.deploy(ctx, TYPE, files, stage)["id"]
    ctx.state.save_deployment(asset_key(FOLDER, name), stage, sid, title, sha)
    return {"object_id": sid, "object_name": title, "url": f"{ctx.host}/genie/rooms/{sid}"}


def _text(items) -> str:
    return "".join("".join(i.get("content") or []) for i in items or [])


def iq_scan(ctx: Ctx, space: dict, description: str) -> dict:
    """IQ Scan of Genie Workbench, with table and column descriptions completed from Unity Catalog (as the Workbench does)."""
    data = copy.deepcopy(space)
    data["description"] = description
    srcs = [t for key in ("tables", "metric_views") for t in (data.get("data_sources") or {}).get(key) or []]
    names = [s["identifier"].replace("`", "") for s in srcs]
    info = object_info(ctx, names)
    cols: dict[str, list[dict]] = {}
    by_schema: dict[tuple[str, str], list[str]] = {}
    for n in names:
        parts = n.split(".")
        if len(parts) == 3:
            by_schema.setdefault((parts[0], parts[1]), []).append(parts[2])
    for (cat, sch), tables in by_schema.items():
        try:
            for r in ctx.sql(f"SELECT table_name, column_name, comment FROM `{cat}`.information_schema.columns "
                             f"WHERE table_schema = {lit(sch)} AND table_name IN ({', '.join(lit(t) for t in tables)})"):
                cols.setdefault(f"{cat}.{sch}.{r['table_name']}".lower(), []).append(
                    {"column_name": r["column_name"], "comment": r["comment"] or ""})
        except Exception:  # noqa: BLE001
            pass
    for s, n in zip(srcs, names):
        if not (s.get("description") or s.get("comment")) and info[n.lower()]["comment"]:
            s["comment"] = info[n.lower()]["comment"]
        if not s.get("columns") and cols.get(n.lower()):
            s["columns"] = cols[n.lower()]
    r = scoring.calculate_score(data)
    checks = [{"label": c["label"], "ok": bool(c["passed"]), "detail": c.get("detail") or "", "severity": c.get("severity")}
              for c in r["checks"][:scoring.CONFIG_CHECK_COUNT]]
    score = sum(c["ok"] for c in checks)
    return {"score": score, "total": len(checks), "maturity": r.get("maturity") or "", "checks": checks}


def benchmark(ctx: Ctx, space_id: str, timeout_s: int = 1500) -> dict:
    base = f"/api/2.0/genie/spaces/{space_id}/eval-runs"
    eid = ctx.api("POST", base, body={})["eval_run_id"]
    t0 = time.time()
    while True:
        st = ctx.api("GET", f"{base}/{eid}")
        if st.get("eval_run_status") not in ("RUNNING", "PENDING", "QUEUED", "EVALUATING", None):
            break
        if time.time() - t0 > timeout_s:
            raise TimeoutError("Benchmark did not finish in time")
        time.sleep(10)
    n, ok = int(st.get("num_questions") or 0), int(st.get("num_correct") or 0)
    return {"eval_run_id": eid, "num_questions": n, "num_correct": ok, "accuracy": round(ok / n, 4) if n else 0.0,
            "seconds": round(time.time() - t0)}


def gate(ctx: Ctx, name: str, files: dict[str, str], stage: str, dep: dict, check: Check) -> dict:
    s = ctx.settings
    asset = json.loads(files["asset.json"])
    space = rendered(ctx, files, stage)
    ins = space.get("instructions") or {}

    desc = (asset.get("description") or "").strip()
    minimum = int(check.param("description", "min_chars", 30))
    check.add("description", len(desc) >= minimum, "d.description", n=len(desc), min=minimum)

    txt = _text(ins.get("text_instructions")).strip()
    check.add("instructions", bool(txt), "d.instructions_ok" if txt else "d.instructions_missing", n=len(txt))

    for rid, items in (("sample_questions", (space.get("config") or {}).get("sample_questions")),
                       ("sql_examples", ins.get("example_question_sqls")),
                       ("benchmarks", (space.get("benchmarks") or {}).get("questions"))):
        mn = int(check.param(rid, "min", 1))
        check.add(rid, len(items or []) >= mn, "d.count_min", n=len(items or []), min=mn)

    dev = s.env("dev")
    leftovers = render.references(json.dumps(space), dev.catalog, dev.schema) if stage != "dev" else []
    check.add("no_dev_refs", not leftovers, "d.dev_refs" if leftovers else "d.no_dev_refs", list=", ".join(leftovers))

    sources = _sources(space)
    check_dependencies(ctx, check, sources, stage)

    if check.active("tables_described"):
        info = object_info(ctx, sources)
        missing = []
        for t in sources:
            cat, sch, tbl = t.split(".")
            if info[t.lower()]["exists"] and not info[t.lower()]["comment"]:
                missing.append(tbl)
            cols = ctx.sql(f"SELECT column_name FROM `{cat}`.information_schema.columns WHERE table_schema = '{sch}' "
                           f"AND table_name = '{tbl}' AND (comment IS NULL OR comment = '')")
            missing += [f"{tbl}.{c['column_name']}" for c in cols]
        check.add("tables_described", not missing, "d.missing_descriptions" if missing else "d.all_described",
                  n=len(missing), list=", ".join(missing[:8]))

    extras = {}
    if check.active("iq_score"):
        mn = int(check.param("iq_score", "min", 7))
        iq = iq_scan(ctx, space, desc)
        extras["iq"] = iq
        missing = [c["label"] for c in iq["checks"] if not c["ok"]]
        check.add("iq_score", iq["score"] >= mn, "d.iq_score", score=iq["score"], total=iq["total"], min=mn, list=", ".join(missing))

    if check.active("benchmark_accuracy"):
        mn = float(check.param("benchmark_accuracy", "min_accuracy", 0.8))
        try:
            b = benchmark(ctx, dep["object_id"])
            extras["benchmark"] = b
            check.add("benchmark_accuracy", b["accuracy"] >= mn, "d.benchmark", pct=round(100 * b["accuracy"], 1),
                      ok=b["num_correct"], total=b["num_questions"], min=round(100 * mn))
        except Exception as exc:  # noqa: BLE001
            check.add("benchmark_accuracy", False, "d.benchmark_error", error=str(exc)[:160])

    check.results += ai_rules(ctx, TYPE, asset["title"], json.dumps({"description": desc, **space}, ensure_ascii=False))
    return extras


def certify(ctx: Ctx, name: str, files: dict[str, str], dep: dict, meta: dict, version: int) -> dict:
    s = ctx.settings
    ctx.api("PATCH", f"/api/2.0/permissions/genie/{dep['object_id']}", body={
        "access_control_list": [{"group_name": s.consumers_workspace_group, "permission_level": "CAN_RUN"}]})
    ctx.log(f"Granted CAN_RUN on Genie space {dep['object_id']} to {s.consumers_workspace_group}")
    tags = certification_tags(meta, version)
    tag_workspace_object(ctx, "geniespaces", dep["object_id"], tags)
    asset = json.loads(files["asset.json"])
    return {"tags": tags, "description": asset.get("description") or "", "sources": _sources(rendered(ctx, files, "prod"))}
