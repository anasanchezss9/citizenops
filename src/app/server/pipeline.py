"""Promotion flow: export from dev, version in git, staging gate, tech lead approval, production and certification.

The staging and production stages run the same core (citizenops.promote) under one of two orchestrators:
- jobs: the app commits to main and triggers the Databricks job with the commit sha;
- github_actions: the app opens a pull request; the workflow on the PR runs staging, the merge to main runs production.
Either way the stage writes its result to the stage_runs table, which is what the app waits for.
"""

from __future__ import annotations

import json
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from databricks.sdk import WorkspaceClient

from citizenops import checks, i18n
from citizenops.assets import ADAPTERS
from citizenops.assets.base import Ctx, asset_key
from citizenops.sql import Sql
from citizenops.state import State, now

from . import config, gitclient
from .store import STORE

STEPS = ["export", "git", "staging", "approval", "prod"]
ORCHESTRATORS = ("jobs", "github_actions")
WAIT_S = {"jobs": 30 * 60, "github_actions": 45 * 60}
GIT_LOCK = threading.Lock()

_SP: WorkspaceClient | None = None


def sp() -> WorkspaceClient:
    global _SP
    if _SP is None:
        _SP = WorkspaceClient()
    return _SP


def host() -> str:
    return sp().config.host.rstrip("/")


def make_ctx(w: WorkspaceClient | None = None) -> Ctx:
    w = w or sp()
    sql = Sql(w, config.SETTINGS.warehouse_id)
    return Ctx(settings=config.SETTINGS, w=w, sql=sql, state=STORE.state, log=lambda m: None)


def init() -> None:
    w = sp()
    STORE.init(State(config.SETTINGS, Sql(w, config.SETTINGS.warehouse_id)))
    resume()


def _as_user(fn, token: str | None, asset_type: str):
    """Read dev with the identity of who uses the app; fall back to the app service principal."""
    if token and config.IS_APP and asset_type != "dashboard":
        try:
            return fn(make_ctx(WorkspaceClient(host=host(), token=token, auth_type="pat")))
        except Exception as exc:  # noqa: BLE001
            print(f"user token failed for {asset_type}, using the app service principal: {str(exc)[:200]}")
    return fn(make_ctx())


def name_of(email: str) -> str:
    for p in (config.persona("analyst"), config.persona("techlead")):
        if p["email"] and p["email"].lower() == (email or "").lower():
            return p["name"]
    return (email or "").split("@")[0].split("+")[0].replace(".", " ").title()


# ---------------------------------------------------------------------------
# reads
# ---------------------------------------------------------------------------
def registry() -> list[dict]:
    return STORE.cached("registry", 10, STORE.state.registry)


def rules() -> list[dict]:
    return STORE.cached("rules", 30, STORE.state.rules)


def summary(p: dict) -> dict:
    h = p.get("staging") or {}
    return {k: p.get(k) for k in ("id", "asset_key", "asset_type", "name", "title", "owner_name", "owner_email", "area", "attempt",
                                  "created_at", "status", "orchestrator", "approved_at")} | {
        "n_ok": h.get("n_ok"), "n_total": h.get("n_total"), "pr": (p.get("git") or {}).get("pr"),
        "decision": (p.get("approval") or {}).get("decision")}


def list_assets(token: str | None, asset_type: str) -> dict:
    adapter = ADAPTERS[asset_type]
    items = STORE.cached(f"dev:{asset_type}", 20, lambda: _as_user(adapter.list_dev, token, asset_type))
    latest: dict[str, dict] = {}
    for p in STORE.all():
        key = p.get("asset_key") or asset_key(adapter.FOLDER, p.get("name", ""))
        latest.setdefault(key, p)
    certified = {r["asset_key"]: r for r in registry()}
    out = []
    for it in items:
        key = asset_key(adapter.FOLDER, it["name"])
        last = latest.get(key)
        out.append({**it, "key": key, "last": summary(last) if last else None,
                    "certified": {k: certified[key][k] for k in ("version", "object_url", "certified_at")} if key in certified else None})
    return {"assets": out, "type": asset_type}


def overview() -> dict:
    ps = STORE.all()
    by = lambda st: sum(1 for p in ps if p["status"] == st)  # noqa: E731
    return {"total": len(ps), "certified": by("CERTIFIED"), "rejected": by("REJECTED"), "pending": by("AWAITING_APPROVAL"),
            "in_flight": by("IN_PROGRESS") + by("PUBLISHING"), "registry": len(registry())}


def _num(v):
    return None if v in (None, "") else round(float(v), 2)


def deploys() -> dict:
    """KPIs of the deploys page, read from the same views as the AI/BI dashboard."""
    def load():
        st = STORE.state
        k = st.sql(f"""SELECT sum(is_certified) AS certified, percentile(lead_time_minutes, 0.5) AS lead_time,
                       avg(first_pass) AS first_pass, count(*) AS promotions FROM {st.T('vw_promotions')}""")[0]
        runs = st.sql(f"SELECT count(*) AS n FROM {st.T('vw_stage_runs')}")[0]["n"]
        top = st.sql(f"""SELECT rule, count(*) AS n FROM {st.T('vw_rule_failures')} WHERE stage = 'staging'
                         GROUP BY rule ORDER BY n DESC, rule LIMIT 6""")
        recent = st.sql(f"""SELECT r.stage, r.asset_type, r.orchestrator, r.status, r.n_ok, r.n_total, r.seconds,
                              r.finished_iso AS finished_at, p.title, p.owner_name, p.attempt
                            FROM {st.T('vw_stage_runs')} r LEFT JOIN {st.T('vw_promotions')} p USING (promotion_id)
                            ORDER BY r.finished_at DESC LIMIT 8""")
        did = config.DEPLOYS_DASHBOARD_ID
        return {"certified": int(k["certified"] or 0), "promotions": int(k["promotions"] or 0), "runs": int(runs or 0),
                "lead_time": _num(k["lead_time"]), "first_pass": _num(k["first_pass"]),
                "top_rules": [{"rule": r["rule"], "n": int(r["n"])} for r in top],
                "recent": [r | {"n_ok": int(r["n_ok"] or 0), "n_total": int(r["n_total"] or 0), "seconds": _num(r["seconds"])} for r in recent],
                "dashboard_url": f"{host()}/sql/dashboardsv3/{did}/published" if did else ""}
    return STORE.cached("deploys", 15, load)


# ---------------------------------------------------------------------------
# promotion
# ---------------------------------------------------------------------------
def _log(p: dict, step: str, msg: str) -> None:
    with STORE.lock:
        p["steps"][step].setdefault("log", []).append(f"{now()[11:19]} {msg}")
    STORE.save(p)


def _step(p: dict, step: str, status: str, msg: str | None = None, **info) -> None:
    with STORE.lock:
        e = p["steps"][step]
        if status in ("running", "waiting") and not e.get("started"):
            e["started"] = now()
        if status in ("ok", "failed", "skipped"):
            e["finished"] = now()
        e["status"] = status
        e.update(info)
        if msg:
            e.setdefault("log", []).append(f"{now()[11:19]} {msg}")
    STORE.save(p)


def _fail(p: dict, step: str, exc: Exception) -> None:
    traceback.print_exc()
    p["error"] = str(exc)[:1500]
    p["status"] = "ERROR"
    _step(p, step, "failed", f"ERROR: {exc}")


def new_promotion(asset_type: str, ref: str, name: str, email: str, token: str | None, area: str) -> dict:
    adapter = ADAPTERS[asset_type]
    key = asset_key(adapter.FOLDER, name)
    for p in STORE.all():
        if p.get("asset_key") == key and p["status"] in ("IN_PROGRESS", "PUBLISHING", "AWAITING_APPROVAL"):
            raise ValueError("ui.err.in_flight")
    attempt = 1 + sum(1 for p in STORE.all() if p.get("asset_key") == key)
    pid = "p" + uuid.uuid4().hex[:10]
    p = {"id": pid, "asset_type": asset_type, "asset_key": key, "name": name, "title": name, "dev_ref": ref,
         "status": "IN_PROGRESS", "orchestrator": STORE.orchestrator, "owner_email": email, "owner_name": name_of(email),
         "area": area, "attempt": attempt, "created_at": now(), "git": {}, "error": "",
         "steps": {s: {"status": "pending", "log": []} for s in STEPS}}
    STORE.save(p)
    threading.Thread(target=_run, args=(pid, token), daemon=True).start()
    return p


def _run(pid: str, token: str | None) -> None:
    p = STORE.get(pid)
    step = "export"
    try:
        files = _export(p, token)
        step = "git"
        _git(p, files)
        step = "staging"
        _start_stage(p, "staging")
        _finish_staging(p)
    except Exception as exc:  # noqa: BLE001
        _fail(p, step, exc)


def _export(p: dict, token: str | None) -> dict[str, str]:
    adapter = ADAPTERS[p["asset_type"]]
    _step(p, "export", "running", f"Exporting {p['dev_ref']} from dev ({config.SETTINGS.env('dev').folder or config.SETTINGS.env('dev').schema})")
    name, files = _as_user(lambda c: adapter.export(c, p["dev_ref"]), token, p["asset_type"])
    asset = json.loads(files["asset.json"])
    with STORE.lock:
        p.update(name=name, asset_key=asset_key(adapter.FOLDER, name), title=asset.get("title") or name, main_file=adapter.MAIN,
                 definition=files[adapter.MAIN][:200_000])
    _step(p, "export", "ok", f"Exported {', '.join(files)}")
    return files


def _pr_body(p: dict, lang: str) -> str:
    marker = json.dumps({"asset": p["asset_key"], "promotion_id": p["id"], "stage": "staging"})
    t = lambda k, **kw: i18n.t(lang, k, **kw)  # noqa: E731
    return "\n".join([
        t("pr.intro", owner=p["owner_name"], area=p["area"], type=t(f"type.{p['asset_type']}")),
        "", f"- {t('pr.asset')}: `{p['asset_key']}`", f"- {t('pr.dev')}: `{p['dev_ref']}`",
        f"- {t('pr.promotion')}: `{p['id']}` · {t('pr.attempt')} {p['attempt']}",
        "", t("pr.flow"), "", f"<!-- citizenops: {marker} -->"])


def _git(p: dict, files: dict[str, str]) -> None:
    if not gitclient.enabled():
        raise RuntimeError("Git is not configured (repository or token missing)")
    g = gitclient.client()
    _step(p, "git", "running", f"Versioning in {g.full}")
    repo = STORE.cached("repo", 3600, lambda: g.ensure_repo(f"Business-built data products of {config.SETTINGS.company}, versioned by CitizenOps",
                                                            config.GIT_PUBLIC))
    folder = f"assets/{p['asset_key']}/"
    paths = {folder + fn: content for fn, content in files.items()}
    author = {"name": p["owner_name"], "email": p["owner_email"]}
    msg = f"{p['asset_key']}: promote to production\n\nPromotion {p['id']} (attempt {p['attempt']}) by {p['owner_name']}, {p['area']}."
    info = {"repo": {"full_name": repo["full_name"], "url": repo["url"]}, "base": repo["branch"]}
    if p["orchestrator"] == "jobs":
        with GIT_LOCK:
            c = g.commit(repo["branch"], paths, msg, author)
        info.update(branch=repo["branch"], sha=c["sha"], commits=[c], folder_url=g.tree_url(c["sha"], folder))
        with STORE.lock:
            p["git"] = info
        _step(p, "git", "ok", f"Commit {c['short']} on {repo['branch']} (author {author['name']})")
        return
    branch = f"citizenops/{p['name']}-{p['id']}"
    msg += f"\n\nCitizenOps-Promotion: {p['id']}\nCitizenOps-Asset: {p['asset_key']}\nCitizenOps-Stage: staging"
    with GIT_LOCK:
        base = g.head(repo["branch"])
        g.create_branch(branch, base)
        c = g.commit(branch, paths, msg, author, parent=base)
    pr = g.open_pr(branch, repo["branch"], f"[CitizenOps] {p['title']} → production", _pr_body(p, config.SETTINGS.language))
    info.update(branch=branch, sha=c["sha"], commits=[c], folder_url=g.tree_url(branch, folder), pr=pr)
    with STORE.lock:
        p["git"] = info
    _step(p, "git", "ok", f"Commit {c['short']} on {branch}, pull request #{pr['number']} opened")


# ---------------------------------------------------------------------------
# stages (both orchestrators write to stage_runs; the app waits for that row)
# ---------------------------------------------------------------------------
def _start_stage(p: dict, stage: str) -> None:
    sha = p["git"].get("merge_sha") if stage == "prod" and p["orchestrator"] == "github_actions" else p["git"]["sha"]
    if p["orchestrator"] == "jobs":
        if not config.JOB_ID:
            raise RuntimeError("CITIZENOPS_JOB_ID is not set")
        run = sp().jobs.run_now(job_id=int(config.JOB_ID), job_parameters={
            "promotion_id": p["id"], "asset": p["asset_key"], "stage": stage, "sha": sha}).response
        url = f"{host()}/jobs/{config.JOB_ID}/runs/{run.run_id}"
        _step(p, stage, "running", f"Databricks job run {run.run_id} started for {sha[:7]}", run_id=run.run_id, run_url=url, sha=sha)
    else:
        _step(p, stage, "running", f"Waiting for the GitHub Actions workflow on {sha[:7]}", sha=sha)
    _wait_stage(p, stage)


def _probe_job(p: dict, stage: str) -> str | None:
    """Error message if the job run ended without reporting a result."""
    rid = p["steps"][stage].get("run_id")
    if not rid:
        return None
    r = sp().jobs.get_run(rid)
    lc = r.state.life_cycle_state.value if r.state and r.state.life_cycle_state else ""
    if lc in ("TERMINATED", "SKIPPED", "INTERNAL_ERROR"):
        return f"job run ended ({r.state.result_state.value if r.state.result_state else lc}): {r.state.state_message or ''}"
    return None


def _probe_actions(p: dict, stage: str) -> str | None:
    e = p["steps"][stage]
    runs = gitclient.client().workflow_runs(e["sha"], "pull_request" if stage == "staging" else "push")
    if runs:
        run = runs[0]
        if e.get("run_url") != run["url"]:
            _step(p, stage, "running", f"Workflow run: {run['url']}", run_url=run["url"])
        if run["status"] == "completed":
            return f"workflow {run['name']} finished ({run['conclusion']}) without reporting a result"
    return None


def _wait_stage(p: dict, stage: str) -> None:
    t0, grace, probe = time.time(), None, _probe_job if p["orchestrator"] == "jobs" else _probe_actions
    i = 0
    while True:
        r = STORE.state.stage_run(p["id"], stage)
        if r:
            if r.get("run_ref") and not r["run_ref"].startswith("http"):
                r["run_ref"] = f"{host()}/{r['run_ref']}"
            with STORE.lock:
                p[stage] = {k: r.get(k) for k in ("status", "passed", "n_ok", "n_total", "results", "object_id", "object_name",
                                                  "object_url", "run_ref", "sha", "orchestrator", "finished_at")}
                if r.get("run_ref") and not p["steps"][stage].get("run_url"):
                    p["steps"][stage]["run_url"] = r["run_ref"]
            for line in (r.get("results") or {}).get("log") or []:
                p["steps"][stage]["log"].append(line)
            return
        if i % 3 == 0:
            try:
                err = probe(p, stage)
            except Exception as exc:  # noqa: BLE001
                print(f"probe failed: {exc}")
                err = None
            if err:
                grace = grace or time.time()
                if time.time() - grace > 20:
                    raise RuntimeError(err)
        if time.time() - t0 > WAIT_S[p["orchestrator"]]:
            raise TimeoutError(f"No result from {p['orchestrator']} after {WAIT_S[p['orchestrator']] // 60} minutes")
        i += 1
        time.sleep(4)


def _finish_staging(p: dict) -> None:
    r = p["staging"]
    if r["status"] == "ERROR":
        p["error"] = (r.get("results") or {}).get("error") or "Staging run failed"
        p["status"] = "ERROR"
        _step(p, "staging", "failed", f"Staging error: {p['error'][:300]}")
        return
    if not r["passed"]:
        p["status"] = "REJECTED"
        _step(p, "staging", "failed", f"Staging gate: {r['n_ok']} of {r['n_total']} rules passed")
        pr = (p.get("git") or {}).get("pr")
        if pr:
            # The next attempt opens its own pull request; the branch stays so the version link keeps working.
            try:
                g = gitclient.client()
                g.comment(pr["number"], f"❌ {i18n.t(config.SETTINGS.language, 'pr.rejected', ok=r['n_ok'], total=r['n_total'])}")
                g.close_pr(pr["number"])
            except Exception:  # noqa: BLE001
                traceback.print_exc()
        return
    _step(p, "staging", "ok", f"Staging gate: {r['n_ok']} of {r['n_total']} rules passed")
    p["status"] = "AWAITING_APPROVAL"
    who = config.persona("techlead")["name"] if config.ROLES.demo_personas else "a tech lead"
    _step(p, "approval", "waiting", f"Waiting for {who}")


def decide(pid: str, decision: str, comment: str, email: str) -> dict:
    p = STORE.get(pid)
    if p["status"] != "AWAITING_APPROVAL":
        raise ValueError("ui.err.not_pending")
    if not config.ROLES.demo_personas and email.lower() == (p.get("owner_email") or "").lower():
        raise PermissionError("ui.err.self_approval")
    approver = name_of(email)
    with STORE.lock:
        p["approval"] = {"decision": "approve" if decision == "approve" else "decline", "name": approver,
                         "email": email, "at": now(), "comment": comment}
    pr = (p.get("git") or {}).get("pr")
    if decision != "approve":
        p["status"] = "DECLINED"
        _step(p, "approval", "failed", f"Declined by {approver}: {comment}")
        if pr:
            try:
                g = gitclient.client()
                g.comment(pr["number"], f"❌ {i18n.t(config.SETTINGS.language, 'pr.declined', name=approver)}\n\n> {comment}")
                g.close_pr(pr["number"])
                g.delete_branch(p["git"]["branch"])
            except Exception:  # noqa: BLE001
                traceback.print_exc()
        return p
    with STORE.lock:
        p.update(approved_by=email, approved_by_name=approver, approved_at=now(), status="PUBLISHING")
    _step(p, "approval", "ok", f"Approved by {approver}: {comment}")
    STORE.save(p, sync=True)
    threading.Thread(target=_publish, args=(pid,), daemon=True).start()
    return p


def _publish(pid: str, resume_wait: bool = False) -> None:
    p = STORE.get(pid)
    try:
        if not resume_wait:
            if p["orchestrator"] == "github_actions":
                g = gitclient.client()
                pr = p["git"]["pr"]
                a = p["approval"]
                m = g.merge(pr["number"], f"{p['asset_key']}: approved by {a['name']} (promotion {p['id']})",
                            f"{a['comment']}\n\nCitizenOps-Promotion: {p['id']}\nCitizenOps-Asset: {p['asset_key']}")
                with STORE.lock:
                    p["git"]["merge_sha"] = m["sha"]
                    p["git"]["commits"].append({"sha": m["sha"], "short": m["sha"][:7], "url": f"{p['git']['repo']['url']}/commit/{m['sha']}",
                                                "at": now(), "message": f"Merge pull request #{pr['number']}", "author": a["name"]})
                    p["git"]["pr"]["state"] = "merged"
                _log(p, "prod", f"Pull request #{pr['number']} merged into {p['git']['base']} ({m['sha'][:7]})")
            _start_stage(p, "prod")
        else:
            _wait_stage(p, "prod")
        r = p["prod"]
        if not r["passed"]:
            p["error"] = (r.get("results") or {}).get("error") or f"Production checks: {r['n_ok']} of {r['n_total']} passed"
            p["status"] = "ERROR"
            _step(p, "prod", "failed", p["error"][:300])
            return
        cert = (r.get("results") or {}).get("certified") or {}
        version = cert.get("version", 1)
        sha = p["git"].get("merge_sha") or p["git"]["sha"]
        try:
            tag = f"{p['name']}/v{version}"
            with STORE.lock:
                p["git"]["tag"] = {"name": tag, "url": gitclient.client().tag(tag, sha)}
                p["git"]["approved_sha"] = sha
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        with STORE.lock:
            p["certified"] = {"version": version, **cert}
            p["status"] = "CERTIFIED"
        _step(p, "prod", "ok", f"Certified v{version}")
        STORE.forget("registry")
        STORE.forget("dev:")
    except Exception as exc:  # noqa: BLE001
        _fail(p, "prod", exc)


def resume() -> None:
    """Promotions whose thread died with the previous app process keep waiting for their stage result."""
    for p in STORE.all():
        if p["status"] == "IN_PROGRESS":
            if p["steps"]["staging"].get("status") == "running":
                threading.Thread(target=_resume_staging, args=(p["id"],), daemon=True).start()
            else:
                p["status"], p["error"] = "ERROR", "Interrupted by an app restart before staging started. Send it again."
                STORE.save(p)
        elif p["status"] == "PUBLISHING" and p["steps"]["prod"].get("status") == "running":
            threading.Thread(target=_publish, args=(p["id"], True), daemon=True).start()


def _resume_staging(pid: str) -> None:
    p = STORE.get(pid)
    try:
        _wait_stage(p, "staging")
        _finish_staging(p)
    except Exception as exc:  # noqa: BLE001
        _fail(p, "staging", exc)


# ---------------------------------------------------------------------------
# check in dev and AI fix (before sending)
# ---------------------------------------------------------------------------
CHECKS: dict[str, dict] = {}
FIXES: dict[str, dict] = {}


def _rules_ctx() -> Ctx:
    return replace(make_ctx(), rules=rules())


def start_check(asset_type: str, ref: str, token: str | None) -> dict:
    if (CHECKS.get(ref) or {}).get("status") == "running":
        return CHECKS[ref]
    CHECKS[ref] = {"status": "running", "type": asset_type, "ref": ref, "started_at": now()}

    def run():
        try:
            name, files = _as_user(lambda c: ADAPTERS[asset_type].export(c, ref), token, asset_type)
            CHECKS[ref] = {"status": "done", **checks.check_dev(_rules_ctx(), asset_type, ref, files, name)}
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            CHECKS[ref] = {"status": "error", "type": asset_type, "ref": ref, "error": str(exc)[:600]}
    threading.Thread(target=run, daemon=True).start()
    return CHECKS[ref]


def _save_fix(ref: str, who: str) -> None:
    try:
        STORE.state.put(f"fix:{ref}", checks.to_json(FIXES[ref]), who)
    except Exception:  # noqa: BLE001
        traceback.print_exc()


def get_fix(ref: str) -> dict | None:
    if ref not in FIXES:
        raw = STORE.state.get(f"fix:{ref}")
        if raw:
            f = json.loads(raw)
            if f.get("before_yaml") and f.get("yaml"):
                f["diff"] = checks.diff(f["before_yaml"], f["yaml"])
            FIXES[ref] = f
    return FIXES.get(ref)


def start_fix(ref: str, email: str) -> dict:
    if (FIXES.get(ref) or {}).get("status") == "running":
        return FIXES[ref]
    st = {"status": "running", "ref": ref, "log": [], "by": email, "started_at": now()}
    FIXES[ref] = st

    def run():
        try:
            p = checks.propose_fix(_rules_ctx(), ref, log=lambda m: st["log"].append(f"{now()[11:19]} {m}"))
            FIXES[ref] = {**p, "log": st["log"], "by": email}
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            FIXES[ref] = {"status": "error", "ref": ref, "error": str(exc)[:600], "log": st["log"], "by": email}
        _save_fix(ref, email)
    threading.Thread(target=run, daemon=True).start()
    return st


def apply_fix(ref: str, email: str, token: str | None) -> dict:
    f = get_fix(ref)
    if not f or f.get("status") not in ("ready", "undone"):
        raise ValueError("ui.err.no_fix")
    previous = _as_user(lambda c: checks.apply_fix(c, ref, f["yaml"]), token, "metric_view")
    f.update(status="applied", previous=previous, applied_at=now(), applied_by=email)
    _save_fix(ref, email)
    CHECKS.pop(ref, None)
    STORE.forget("dev:metric_view")
    return f


def undo_fix(ref: str, email: str, token: str | None) -> dict:
    f = get_fix(ref)
    if not f or f.get("status") != "applied" or not f.get("previous"):
        raise ValueError("ui.err.no_fix")
    _as_user(lambda c: checks.apply_fix(c, ref, f["previous"]), token, "metric_view")
    f.update(status="undone", undone_at=now(), undone_by=email)
    _save_fix(ref, email)
    CHECKS.pop(ref, None)
    STORE.forget("dev:metric_view")
    return f


# ---------------------------------------------------------------------------
# rules and settings
# ---------------------------------------------------------------------------
def save_rule(body: dict, who: str) -> dict:
    cur = {(r["asset_type"], r["id"]): r for r in STORE.state.rules()}
    t, rid = body.get("asset_type"), body.get("id")
    if (t, rid) in cur:
        r = {**cur[(t, rid)]}
        for k in ("active", "params", "name", "criterion", "fix"):
            if k in body:
                r[k] = body[k]
    else:
        if not (body.get("name") and body.get("criterion")):
            raise ValueError("ui.err.rule_fields")
        if t not in (*ADAPTERS, "all"):
            raise ValueError("ui.err.rule_type")
        rid = "ai_" + uuid.uuid4().hex[:8]
        r = {"asset_type": t, "id": rid, "kind": "ai", "active": True, "params": {}, "name": body["name"],
             "criterion": body["criterion"], "fix": body.get("fix", ""), "ord": 100 + len(cur)}
    STORE.state.save_rule(r, who)
    STORE.forget("rules")
    return r


def delete_rule(asset_type: str, rid: str) -> None:
    cur = {(r["asset_type"], r["id"]): r for r in STORE.state.rules()}
    r = cur.get((asset_type, rid))
    if not r or r["kind"] != "ai":
        raise ValueError("ui.err.rule_delete")
    STORE.state.delete_rule(asset_type, rid)
    STORE.forget("rules")


def set_orchestrator(value: str, who: str) -> str:
    if value not in ORCHESTRATORS:
        raise ValueError("ui.err.orchestrator")
    STORE.state.put("orchestrator", value, who)
    STORE.orchestrator = value
    return value


def orchestration_info() -> dict:
    repo = config.SETTINGS.repo
    return {"orchestrator": STORE.orchestrator, "options": list(ORCHESTRATORS),
            "job_url": f"{host()}/jobs/{config.JOB_ID}" if config.JOB_ID else "",
            "repo_url": f"https://github.com/{repo}" if repo else "", "repo": repo,
            "actions_url": f"https://github.com/{repo}/actions" if repo else "", "git_enabled": gitclient.enabled()}


def warm() -> None:
    """Fill the dev listings in the background so the first page load is fast."""
    def one(t):
        try:
            STORE.cached(f"dev:{t}", 20, lambda: ADAPTERS[t].list_dev(make_ctx()))
        except Exception:  # noqa: BLE001
            traceback.print_exc()
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(one, ADAPTERS))
