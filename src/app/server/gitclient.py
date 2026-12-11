"""GitHub REST client for the asset monorepo: commits, branches, pull requests, workflow runs and tags.

The app pushes with the pipeline token (a service account in a real installation); the commit author is the
Databricks user who acted, so the history shows who changed what without anyone touching git.
"""

from __future__ import annotations

import datetime as dt
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from . import config


class GitError(RuntimeError):
    pass


def enabled() -> bool:
    return bool(config.GIT_TOKEN and config.SETTINGS.repo)


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class GitHub:
    API = "https://api.github.com"

    def __init__(self, full_name: str, token: str):
        self.full, self.token = full_name, token
        self._committer: dict = {}

    def req(self, method: str, path: str, body=None, ok404: bool = True):
        req = urllib.request.Request(self.API + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                                              "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "citizenops"})
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = r.read()
                break
            except urllib.error.HTTPError as e:
                if e.code == 404 and ok404:
                    return None
                if e.code >= 500 and attempt < 2:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise GitError(f"{method} {path}: {e.code} {e.read().decode()[:300]}") from e
        return json.loads(data) if data else {}

    # repository ---------------------------------------------------------------
    def committer(self) -> dict:
        if not self._committer:
            me = self.req("GET", "/user") or {}
            login = me.get("login", "citizenops")
            self._committer = {"name": f"CitizenOps ({login})", "email": f"{me.get('id', 0)}+{login}@users.noreply.github.com"}
        return dict(self._committer)

    def ensure_repo(self, description: str, public: bool) -> dict:
        r = self.req("GET", f"/repos/{self.full}")
        created = r is None
        if created:
            owner, name = self.full.split("/")
            me = (self.req("GET", "/user") or {}).get("login")
            path = "/user/repos" if owner == me else f"/orgs/{owner}/repos"
            r = self.req("POST", path, {"name": name, "private": not public, "auto_init": True, "description": description})
        return {"full_name": r["full_name"], "url": r["html_url"], "branch": r.get("default_branch") or "main", "created": created}

    def head(self, branch: str) -> str | None:
        ref = self.req("GET", f"/repos/{self.full}/git/ref/heads/{urllib.parse.quote(branch)}")
        return ref["object"]["sha"] if ref else None

    def create_branch(self, branch: str, from_sha: str) -> None:
        if self.head(branch):
            self.req("PATCH", f"/repos/{self.full}/git/refs/heads/{branch}", {"sha": from_sha, "force": True})
        else:
            self.req("POST", f"/repos/{self.full}/git/refs", {"ref": f"refs/heads/{branch}", "sha": from_sha})

    def commit(self, branch: str, files: dict[str, str], message: str, author: dict, delete: list[str] = (),
               parent: str | None = None) -> dict:
        """One atomic commit with every file (create or replace); paths in `delete` are removed.
        Pass `parent` for a branch created just before: GitHub may not return a new ref right away."""
        parent = parent or self.head(branch)
        if not parent:
            raise GitError(f"Branch {branch} not found in {self.full}")
        base_tree = self.req("GET", f"/repos/{self.full}/git/commits/{parent}")["tree"]["sha"]
        tree = [{"path": p, "mode": "100644", "type": "blob", "content": c} for p, c in files.items()]
        tree += [{"path": p, "mode": "100644", "type": "blob", "sha": None} for p in delete]
        new_tree = self.req("POST", f"/repos/{self.full}/git/trees", {"base_tree": base_tree, "tree": tree})
        now = _now()
        c = self.req("POST", f"/repos/{self.full}/git/commits", {
            "message": message, "tree": new_tree["sha"], "parents": [parent],
            "author": {"name": author["name"], "email": author["email"], "date": now}, "committer": {**self.committer(), "date": now}})
        self.req("PATCH", f"/repos/{self.full}/git/refs/heads/{branch}", {"sha": c["sha"]})
        return {"sha": c["sha"], "short": c["sha"][:7], "url": c["html_url"], "at": now,
                "message": message.splitlines()[0], "author": author["name"], "author_email": author["email"]}

    def list_dir(self, path: str, ref: str) -> list[dict]:
        r = self.req("GET", f"/repos/{self.full}/contents/{urllib.parse.quote(path)}?ref={urllib.parse.quote(ref)}")
        return r if isinstance(r, list) else []

    def tag(self, name: str, sha: str) -> str:
        if self.req("GET", f"/repos/{self.full}/git/ref/tags/{urllib.parse.quote(name)}"):
            self.req("PATCH", f"/repos/{self.full}/git/refs/tags/{name}", {"sha": sha, "force": True})
        else:
            self.req("POST", f"/repos/{self.full}/git/refs", {"ref": f"refs/tags/{name}", "sha": sha})
        return f"https://github.com/{self.full}/tree/{urllib.parse.quote(name)}"

    def tree_url(self, ref: str, path: str) -> str:
        return f"https://github.com/{self.full}/tree/{urllib.parse.quote(ref)}/{urllib.parse.quote(path)}"

    # pull requests --------------------------------------------------------------
    def open_pr(self, head: str, base: str, title: str, body: str) -> dict:
        try:
            pr = self.req("POST", f"/repos/{self.full}/pulls", {"title": title, "head": head, "base": base, "body": body})
        except GitError as e:
            # A retried POST may find the pull request that the failed attempt created after all.
            if "already exists" not in str(e):
                raise
            owner = self.full.split("/")[0]
            found = self.req("GET", f"/repos/{self.full}/pulls?state=open&head={owner}:{urllib.parse.quote(head)}") or []
            if not found:
                raise
            pr = found[0]
        return {"number": pr["number"], "url": pr["html_url"], "state": pr["state"]}

    def pr(self, number: int) -> dict:
        return self.req("GET", f"/repos/{self.full}/pulls/{number}") or {}

    def comment(self, number: int, body: str) -> None:
        self.req("POST", f"/repos/{self.full}/issues/{number}/comments", {"body": body})

    def merge(self, number: int, title: str, message: str) -> dict:
        r = self.req("PUT", f"/repos/{self.full}/pulls/{number}/merge",
                     {"merge_method": "merge", "commit_title": title, "commit_message": message}, ok404=False)
        return {"sha": r["sha"], "merged": r.get("merged", False)}

    def close_pr(self, number: int) -> None:
        self.req("PATCH", f"/repos/{self.full}/pulls/{number}", {"state": "closed"})

    def delete_branch(self, branch: str) -> None:
        try:
            self.req("DELETE", f"/repos/{self.full}/git/refs/heads/{urllib.parse.quote(branch)}")
        except GitError:
            pass

    # workflow runs ---------------------------------------------------------------
    def workflow_runs(self, head_sha: str, event: str | None = None) -> list[dict]:
        q = f"head_sha={head_sha}" + (f"&event={event}" if event else "")
        r = self.req("GET", f"/repos/{self.full}/actions/runs?{q}") or {}
        return [{"id": x["id"], "name": x["name"], "status": x["status"], "conclusion": x.get("conclusion"),
                 "url": x["html_url"], "event": x["event"]} for x in r.get("workflow_runs") or []]


_CLIENT: GitHub | None = None


def client() -> GitHub:
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = GitHub(config.SETTINGS.repo, config.GIT_TOKEN)
    return _CLIENT
