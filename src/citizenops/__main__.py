"""Command line used by the Databricks job and by the GitHub Actions workflows.

  python -m citizenops promote --asset metric_views/mv_x --stage staging --source . --promotion-id P --sha S
  python -m citizenops promote --from-github-event --source . --summary-file $GITHUB_STEP_SUMMARY
  python -m citizenops promote --from-commit HEAD --source .        (Azure DevOps, Jenkins or any CI)
  python -m citizenops promote ... --source github --github-token-secret citizenops/github-token
  python -m citizenops init
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from databricks.sdk import WorkspaceClient

from . import settings as settings_mod
from .assets.base import Ctx
from .promote import run_stage, summary_markdown
from .source import GitHubSource, LocalSource
from .sql import Sql
from .state import State

MARKER = re.compile(r"<!--\s*citizenops:\s*(\{.*?\})\s*-->", re.S)
TRAILER = re.compile(r"^CitizenOps-(Promotion|Asset|Stage):\s*(\S+)\s*$", re.M)


def _job_from_message(msg: str, sha: str) -> dict | None:
    trailers = dict(TRAILER.findall(msg or ""))
    if "Promotion" not in trailers or "Asset" not in trailers:
        return None
    return {"asset": trailers["Asset"], "promotion_id": trailers["Promotion"], "stage": trailers.get("Stage", "prod"), "sha": sha}


def from_commit(rev: str, root: str) -> dict | None:
    """Any CI: the commit of a CitizenOps pull request (Stage: staging) or the merge commit on main (prod).
    A CI that builds a synthetic merge of the pull request is handled by looking at its second parent."""
    def git(*args):
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout.strip()
    for r in (rev, f"{rev}^2"):
        try:
            job = _job_from_message(git("log", "-1", "--format=%B", r), git("rev-parse", r))
        except subprocess.CalledProcessError:
            return None
        if job:
            return job
    return None


def from_github_event() -> dict | None:
    """staging from a pull request opened by the app, prod from the merge commit pushed to main."""
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    if "pull_request" in event:
        pr = event["pull_request"]
        m = MARKER.search(pr.get("body") or "")
        if not m:
            return None
        meta = json.loads(m.group(1))
        return {"asset": meta["asset"], "promotion_id": meta["promotion_id"], "stage": meta.get("stage", "staging"),
                "sha": pr["head"]["sha"], "pr": pr["number"]}
    job = _job_from_message((event.get("head_commit") or {}).get("message") or "",
                            os.environ.get("GITHUB_SHA") or event.get("after", ""))
    return job if job and job["stage"] == "prod" else None


def build_ctx(config: str | None, lang: str | None) -> Ctx:
    s = settings_mod.load(config)
    if lang:
        s.language = lang
    w = WorkspaceClient()
    sql = Sql(w, s.warehouse_id)
    state = State(s, sql)
    return Ctx(settings=s, w=w, sql=sql, state=state, log=lambda m: print(m, flush=True))


def cmd_promote(a) -> int:
    job = {"asset": a.asset, "promotion_id": a.promotion_id or "", "stage": a.stage, "sha": a.sha or ""}
    if a.from_github_event or a.from_commit:
        job = from_github_event() if a.from_github_event else from_commit(a.from_commit, a.source)
        if not job:
            print("No CitizenOps promotion here (no marker in the pull request, no CitizenOps trailers in the commit). Nothing to do.")
            return 0
    if not job["asset"] or job["stage"] not in ("staging", "prod", "dev"):
        print("--asset and --stage are required", file=sys.stderr)
        return 2
    ctx = build_ctx(a.config, a.lang)
    ctx.state.ensure()
    if a.source == "github":
        scope, _, key = a.github_token_secret.partition("/")
        token = os.environ.get("GITHUB_TOKEN") or base64.b64decode(ctx.w.secrets.get_secret(scope=scope, key=key).value).decode()
        src = GitHubSource(a.repo or ctx.settings.repo, job["sha"] or ctx.settings.branch, token)
    else:
        src = LocalSource(a.source)
    files = src.read(job["asset"])
    run_ref = a.run_ref
    if not run_ref and os.environ.get("GITHUB_RUN_ID"):
        run_ref = f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    rec = run_stage(ctx, job["asset"], files, job["stage"], sha=job["sha"], promotion_id=job["promotion_id"],
                    orchestrator=a.orchestrator, run_ref=run_ref)
    md = summary_markdown(rec, ctx.settings.language)
    print(md)
    for path in filter(None, [a.summary_file]):
        with open(path, "a", encoding="utf-8") as f:
            f.write(md)
    if a.comment_file:
        Path(a.comment_file).write_text(md, encoding="utf-8")
    return 0 if rec["passed"] else 1


def cmd_init(a) -> int:
    ctx = build_ctx(a.config, a.lang)
    ctx.state.ensure()
    ctx.state.seed_rules("citizenops-init")
    s = ctx.settings
    for st in ("dev", "staging", "prod"):
        ctx.sql(f"CREATE SCHEMA IF NOT EXISTS `{s.env(st).catalog}`.`{s.env(st).schema}`")
    print("State tables and environment schemas ready.")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="citizenops")
    sub = p.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("promote")
    pr.add_argument("--asset", default="")
    pr.add_argument("--stage", default="staging")
    pr.add_argument("--sha", default="")
    pr.add_argument("--promotion-id", default="")
    pr.add_argument("--source", default=".", help="path of a checkout of the asset repo, or 'github'")
    pr.add_argument("--repo", default="")
    pr.add_argument("--github-token-secret", default="citizenops/github-token")
    pr.add_argument("--from-github-event", action="store_true")
    pr.add_argument("--from-commit", default="", metavar="REV", help="read asset, promotion and stage from the commit trailers")
    pr.add_argument("--orchestrator", default="local")
    pr.add_argument("--run-ref", default="")
    pr.add_argument("--summary-file", default="")
    pr.add_argument("--comment-file", default="")
    pr.add_argument("--config", default=None)
    pr.add_argument("--lang", default=None)
    pr.set_defaults(fn=cmd_promote)
    it = sub.add_parser("init")
    it.add_argument("--config", default=None)
    it.add_argument("--lang", default=None)
    it.set_defaults(fn=cmd_init)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
