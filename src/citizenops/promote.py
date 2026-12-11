"""One stage of a promotion: deploy the files of a commit to the stage environment, run the gate, certify in prod.

The same function runs inside the Databricks job and on the GitHub Actions runner; the result lands in stage_runs.
"""

from __future__ import annotations

import json
from dataclasses import replace

from . import i18n
from .assets import split_key
from .assets.base import Ctx
from .rules import Check
from .state import now

# In production the asset already passed the full gate in staging: re-check only what can break between environments.
PROD_RULES = {"dependencies", "governed_sources", "no_dev_refs", "execution", "queries_run", "widgets_bound"}


def _rules_for(ctx: Ctx, stage: str) -> list[dict]:
    if stage != "prod":
        return ctx.rules
    return [r for r in ctx.rules if r["kind"] == "fixed" and r["id"] in PROD_RULES]


def run_stage(ctx: Ctx, key: str, files: dict[str, str], stage: str, *, sha: str = "", promotion_id: str = "",
              orchestrator: str = "local", run_ref: str = "") -> dict:
    adapter, name = split_key(key)
    lines: list[str] = []
    outer_log = ctx.log

    def log(msg: str) -> None:
        lines.append(msg)
        outer_log(msg)

    ctx = replace(ctx, log=log, rules=ctx.rules or ctx.state.rules())
    rec = {"promotion_id": promotion_id, "stage": stage, "asset_key": key, "asset_type": adapter.TYPE, "sha": sha,
           "orchestrator": orchestrator, "run_ref": run_ref, "started_at": now(), "passed": False, "n_ok": 0, "n_total": 0}
    dep: dict = {}
    results: dict = {}
    try:
        log(f"{key} @ {sha[:12] or 'local'} -> {stage} ({ctx.settings.env(stage).schema})")
        dep = adapter.deploy(ctx, name, files, stage, sha)
        rules = _rules_for(ctx, stage)
        check = Check(adapter.TYPE, rules)
        extras = adapter.gate(replace(ctx, rules=rules), name, files, stage, dep, check)
        passed, n_ok, n_total = check.summary()
        results = {"rules": check.results, **(extras or {})}
        for r in check.results:
            if r["kind"] == "fixed":
                log(f"{'OK  ' if r['ok'] else 'FAIL'} {r['id']}: {i18n.rule_detail('en', r)}")
        if stage == "prod" and passed:
            p = ctx.state.promotion(promotion_id) if promotion_id else {}
            version = ctx.state.next_version(key)
            details = adapter.certify(ctx, name, files, dep, p, version) or {}
            asset = json.loads(files.get("asset.json") or "{}")
            ctx.state.register({
                "asset_key": key, "asset_type": adapter.TYPE, "name": name, "title": asset.get("title") or name,
                "version": version, "status": "certified", "object_id": dep.get("object_id"),
                "object_name": dep.get("object_name"), "object_url": dep.get("url"),
                "description": details.get("description") or asset.get("description") or "",
                "owner_email": p.get("owner_email"), "owner_name": p.get("owner_name"), "area": p.get("area"),
                "approved_by": p.get("approved_by"), "approved_at": p.get("approved_at"), "sha": sha,
                "certified_at": now(), "details": details})
            results["certified"] = {"version": version, **details}
            log(f"Certified {key} v{version}")
        rec.update(status="PASSED" if passed else "FAILED", passed=passed, n_ok=n_ok, n_total=n_total)
    except Exception as exc:  # noqa: BLE001
        log(f"ERROR: {exc}")
        results["error"] = str(exc)[:2000]
        rec.update(status="ERROR")
    results["log"] = lines[-200:]
    rec.update(finished_at=now(), object_id=dep.get("object_id"), object_name=dep.get("object_name"),
               object_url=dep.get("url"), results=results)
    ctx.state.record_run(rec)
    return rec


def summary_markdown(rec: dict, lang: str = "en") -> str:
    """Pull request comment / job summary for one stage run, in the installation language."""
    t = lambda k, **p: i18n.t(lang, k, **p)  # noqa: E731
    res = rec.get("results") or {}
    icon = {"PASSED": "✅", "FAILED": "❌", "ERROR": "⚠️"}.get(rec["status"], "•")
    out = [f"### {icon} CitizenOps · {rec['asset_key']} → {t('stage.' + rec['stage'])}",
           t("md.status", status=t("status." + rec["status"]), ok=rec["n_ok"], total=rec["n_total"])]
    if rec.get("object_url"):
        out.append(t("md.object", name=rec.get("object_name") or "", url=rec["object_url"]))
    if res.get("error"):
        out += ["", f"> {res['error'][:600]}"]
    rows = res.get("rules") or []
    if rows:
        out += ["", f"| | {t('md.rule')} | {t('md.detail')} | {t('md.fix')} |", "|---|---|---|---|"]
        for r in rows:
            fix = "" if r["ok"] else i18n.rule_fix(lang, rec["asset_type"], r)
            cell = lambda s: str(s).replace("|", "\\|").replace("\n", " ")  # noqa: E731
            out.append(f"| {'✅' if r['ok'] else '❌'} | {cell(i18n.rule_name(lang, rec['asset_type'], r))}"
                       f"{' (AI)' if r['kind'] == 'ai' else ''} | {cell(i18n.rule_detail(lang, r))} | {cell(fix)} |")
    if res.get("certified"):
        out += ["", t("md.certified", version=res["certified"]["version"])]
    if rec.get("promotion_id"):
        out += ["", f"<sub>promotion {rec['promotion_id']} · {rec['sha'][:12]}</sub>"]
    return "\n".join(out) + "\n"
