"""Where the asset files come from: a local checkout (GitHub Actions) or the GitHub API at a commit (Databricks job)."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


class LocalSource:
    def __init__(self, root: str | Path):
        self.root = Path(root)

    def read(self, key: str) -> dict[str, str]:
        d = self.root / "assets" / key
        if not d.is_dir():
            raise FileNotFoundError(f"assets/{key} not found in {self.root}")
        return {p.relative_to(d).as_posix(): p.read_text(encoding="utf-8") for p in sorted(d.rglob("*"))
                if p.is_file() and ".databricks" not in p.parts}


class GitHubSource:
    API = "https://api.github.com"

    def __init__(self, repo: str, ref: str, token: str):
        self.repo, self.ref, self.token = repo, ref, token

    def _get(self, path: str, raw: bool = False):
        req = urllib.request.Request(self.API + path, headers={
            "Authorization": f"Bearer {self.token}", "User-Agent": "citizenops", "X-GitHub-Api-Version": "2022-11-28",
            "Accept": "application/vnd.github.raw" if raw else "application/vnd.github+json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
        except urllib.error.HTTPError as e:
            raise FileNotFoundError(f"GitHub {path}: {e.code} {e.read().decode()[:200]}") from e
        return data.decode("utf-8") if raw else json.loads(data)

    def read(self, key: str) -> dict[str, str]:
        ref = urllib.parse.quote(self.ref)
        prefix = f"assets/{key}/"
        tree = self._get(f"/repos/{self.repo}/git/trees/{ref}?recursive=1")
        paths = [t["path"] for t in tree.get("tree") or [] if t["type"] == "blob" and t["path"].startswith(prefix)]
        if not paths:
            raise FileNotFoundError(f"{prefix} not found in {self.repo}@{self.ref}")
        return {p[len(prefix):]: self._get(f"/repos/{self.repo}/contents/{urllib.parse.quote(p)}?ref={ref}", raw=True)
                for p in paths}
