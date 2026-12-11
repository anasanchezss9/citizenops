"""End-to-end run against the deployed app, through its API (the same calls the UI makes).

    python scripts/e2e.py jobs      # mv_returns fails, AI fix, resend, approve; then the Genie space and the dashboard
    python scripts/e2e.py actions   # the same on GitHub Actions (needs a runner that reaches the workspace)
    python scripts/e2e.py status

Uses the token of the CLI profile (DATABRICKS_CONFIG_PROFILE, default DEFAULT), the app URL in CITIZENOPS_APP and the
demo personas: requests with X-Role: techlead act as the tech lead.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time

import requests

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")
sys.path.insert(0, SRC)
from citizenops import settings as settings_mod  # noqa: E402

PROFILE = os.environ.get("DATABRICKS_CONFIG_PROFILE", "DEFAULT")
APP = os.environ.get("CITIZENOPS_APP", "").rstrip("/") or sys.exit("set CITIZENOPS_APP to the app URL")
_dev = settings_mod.load(os.path.join(SRC, "citizenops.yml")).env("dev")
DEV = f"{_dev.catalog}.{_dev.schema}"
FINAL = {"CERTIFIED", "REJECTED", "ERROR", "DECLINED", "AWAITING_APPROVAL"}
_token: dict = {}


def token() -> str:
    if not _token or time.time() > _token["exp"]:
        out = json.loads(subprocess.check_output(["databricks", "auth", "token", "-p", PROFILE], text=True))
        _token.update(value=out["access_token"], exp=time.time() + 600)
    return _token["value"]


def api(method: str, path: str, body: dict | None = None, techlead: bool = False):
    h = {"Authorization": f"Bearer {token()}"} | ({"X-Role": "techlead"} if techlead else {})
    r = requests.request(method, APP + path, json=body, headers=h, timeout=120)
    if r.status_code >= 400:
        raise RuntimeError(f"{method} {path}: {r.status_code} {r.text[:400]}")
    return r.json()


def log(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def asset(type_: str, title: str) -> dict:
    for a in api("GET", f"/api/assets?type={type_}&refresh=1")["assets"]:
        if a["title"] == title or a["ref"].endswith("." + title):
            return a
    raise LookupError(f"{type_} {title} not found in dev")


def wait(pid: str, until=FINAL, timeout=1500) -> dict:
    t0, last = time.time(), None
    while time.time() - t0 < timeout:
        p = api("GET", f"/api/promotions/{pid}")
        step = next((s for s in ("export", "git", "staging", "approval", "prod") if p["steps"][s]["status"] in ("running", "waiting")), "")
        if (p["status"], step) != last:
            log(f"  {p['status']} {step}")
            last = (p["status"], step)
        if p["status"] in until:
            return p
        time.sleep(5)
    raise TimeoutError(pid)


def gate(p: dict, stage: str = "staging") -> str:
    r = p.get(stage) or {}
    bad = [x["id"] for x in (r.get("results") or {}).get("rules", []) if not x["ok"]]
    return f"{r.get('n_ok')}/{r.get('n_total')}" + (f" failing {bad}" if bad else "")


def send(type_: str, title: str, area: str) -> dict:
    a = asset(type_, title)
    p = api("POST", "/api/promote", {"type": type_, "ref": a["ref"], "name": a.get("name") or a["title"], "area": area})
    log(f"sent {type_} {title} (attempt {p['attempt']}, {p['id']})")
    p = wait(p["id"])
    log(f"  staging gate {gate(p)}")
    return p


def approve(p: dict, comment: str) -> dict:
    api("POST", f"/api/promotions/{p['id']}/decide", {"decision": "approve", "comment": comment}, techlead=True)
    log(f"approved {p['title']}")
    p = wait(p["id"], {"CERTIFIED", "ERROR"})
    log(f"  prod gate {gate(p, 'prod')} -> {p['status']}")
    return p


def ai_fix(ref: str) -> dict:
    api("POST", "/api/fix", {"ref": ref})
    t0 = time.time()
    while True:
        f = api("GET", f"/api/fix?ref={ref}")
        if f["status"] != "running":
            break
        time.sleep(5)
    if f["status"] != "ready":
        raise RuntimeError(f"AI fix: {f}")
    log(f"AI fix ready in {time.time() - t0:.0f}s: rules {f['before']['n_ok']} -> {f['after']['n_ok']}/{f['after']['n_total']}")
    api("POST", "/api/fix/apply", {"ref": ref})
    log("AI fix applied to dev")
    return f


def jobs() -> None:
    t0 = time.time()
    p = send("metric_view", "mv_returns", "Merchandising")
    if p["status"] == "REJECTED":
        ai_fix(f"{DEV}.mv_returns")
        p = send("metric_view", "mv_returns", "Merchandising")
    approve(p, "Region breakdown looks right, approved.")
    deps()
    log(f"done in {(time.time() - t0) / 60:.1f} min")


def deps() -> None:
    """The Genie space and the dashboard read mv_sales: blocked in staging until it is in production."""
    g = send("genie_space", "BricksStore - Sales", "Sales")
    if g["status"] == "REJECTED":
        log("Genie space blocked until its metric view is certified; sending mv_sales")
        approve(send("metric_view", "mv_sales", "Sales"), "Certified sales measures, approved.")
        g = send("genie_space", "BricksStore - Sales", "Sales")
    approve(g, "Benchmarks pass, approved.")

    d = send("dashboard", "BricksStore - Sales overview", "Sales")
    approve(d, "Approved.")


def orchestrator(value: str) -> None:
    api("POST", "/api/settings", {"orchestrator": value}, techlead=True)
    log(f"orchestrator: {value}")


def actions() -> None:
    """The same flow on GitHub Actions: pull request, staging workflow, approval merges, production workflow.
    The Genie space and the dashboard are re-sent unchanged, so their pull requests carry no file changes."""
    orchestrator("github_actions")
    try:
        t0 = time.time()
        p = send("metric_view", "mv_returns", "Merchandising")
        if p["status"] == "REJECTED":
            ai_fix(f"{DEV}.mv_returns")
            p = send("metric_view", "mv_returns", "Merchandising")
        approve(p, "Region breakdown looks right, approved.")
        log(f"mv_returns done in {(time.time() - t0) / 60:.1f} min")
        approve(send("genie_space", "BricksStore - Sales", "Sales"), "Benchmarks pass, approved.")
        approve(send("dashboard", "BricksStore - Sales overview", "Sales"), "Approved.")
        log(f"done in {(time.time() - t0) / 60:.1f} min")
    finally:
        orchestrator("jobs")


def status() -> None:
    for p in api("GET", "/api/promotions")["promotions"]:
        print(p["created_at"], p["status"], p["asset_type"], p["title"], f"attempt {p['attempt']}", p.get("orchestrator"))
    print(json.dumps(api("GET", "/api/deploys"), indent=1)[:1500])


if __name__ == "__main__":
    {"jobs": jobs, "deps": deps, "actions": actions, "status": status}[sys.argv[1] if len(sys.argv) > 1 else "status"]()
