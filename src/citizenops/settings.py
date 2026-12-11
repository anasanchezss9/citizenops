"""Installation settings, read from citizenops.yml (same file in the app, the job and the asset repo)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

STAGES = ("dev", "staging", "prod")


@dataclass
class Env:
    name: str
    catalog: str
    schema: str
    folder: str
    suffix: str = ""
    host: str = ""

    def fq(self, name: str) -> str:
        return f"{self.catalog}.{self.schema}.{name}"

    @property
    def location(self) -> str:
        return f"{self.catalog}.{self.schema}"


@dataclass
class Person:
    name: str
    email: str


@dataclass
class Roles:
    tech_leads: list[str] = field(default_factory=list)
    admins: list[str] = field(default_factory=lambda: ["admins"])
    demo_personas: bool = True
    analyst: Person | None = None
    tech_lead: Person | None = None


@dataclass
class Settings:
    company: str
    catalog: str
    warehouse_id: str
    state_schema: str
    environments: dict[str, Env]
    source_schemas: list[str] = field(default_factory=list)
    consumers_group: str = "account users"
    consumers_workspace_group: str = "users"
    llm_endpoint: str = "databricks-claude-opus-4-6"
    language: str = "en"
    repo: str = ""
    branch: str = "main"
    token_secret: str = "citizenops/github-token"
    bundle_root: str = "/Workspace/Shared/citizenops/.bundles"
    areas: list[str] = field(default_factory=list)
    roles: Roles = field(default_factory=Roles)

    def env(self, name: str) -> Env:
        return self.environments[name]

    def table(self, name: str) -> str:
        return f"`{self.catalog}`.`{self.state_schema}`.`{name}`"

    def certified_sources(self) -> set[str]:
        """Source layers as lower-case catalog.schema (a bare schema uses the default catalog)."""
        return {(s if "." in s else f"{self.catalog}.{s}").lower() for s in self.source_schemas}

    def to_dict(self) -> dict:
        r = self.roles
        return {
            "company": self.company, "catalog": self.catalog, "warehouse_id": self.warehouse_id,
            "state_schema": self.state_schema, "source_schemas": self.source_schemas,
            "consumers_group": self.consumers_group, "consumers_workspace_group": self.consumers_workspace_group,
            "llm_endpoint": self.llm_endpoint, "language": self.language, "areas": self.areas,
            "bundle_root": self.bundle_root,
            "git": {"repo": self.repo, "branch": self.branch, "token_secret": self.token_secret},
            "roles": {"tech_leads": r.tech_leads, "admins": r.admins, "demo_personas": r.demo_personas,
                      "personas": {k: {"name": p.name, "email": p.email} for k, p in
                                   (("analyst", r.analyst), ("tech_lead", r.tech_lead)) if p}},
            "environments": {k: {"catalog": e.catalog, "schema": e.schema, "folder": e.folder, "suffix": e.suffix,
                                 **({"host": e.host} if e.host else {})} for k, e in self.environments.items()},
        }


def _person(d: dict | None) -> Person | None:
    return Person(name=d.get("name") or d["email"].split("@")[0], email=d["email"]) if d and d.get("email") else None


def _list(v) -> list[str]:
    if isinstance(v, str):
        v = v.split(",")
    return [x.strip() for x in (v or []) if str(x).strip()]


def from_dict(d: dict) -> Settings:
    catalog = d["catalog"]
    envs = {k: Env(name=k, catalog=v.get("catalog") or catalog, schema=v["schema"], folder=v.get("folder", ""),
                   suffix=v.get("suffix", ""), host=v.get("host", "")) for k, v in (d.get("environments") or {}).items()}
    missing = [s for s in STAGES if s not in envs]
    if missing:
        raise ValueError(f"citizenops.yml is missing environments: {', '.join(missing)}")
    git = d.get("git") or {}
    rd = d.get("roles") or {}
    personas = rd.get("personas") or {}
    env_flag = os.environ.get("CITIZENOPS_DEMO_PERSONAS")
    roles = Roles(
        tech_leads=_list(os.environ.get("CITIZENOPS_TECH_LEADS") or rd.get("tech_leads")),
        admins=_list(os.environ.get("CITIZENOPS_ADMINS") or rd.get("admins") or ["admins"]),
        demo_personas=(env_flag.lower() in ("1", "true", "yes")) if env_flag else bool(rd.get("demo_personas", True)),
        analyst=_person(personas.get("analyst")), tech_lead=_person(personas.get("tech_lead")),
    )
    return Settings(
        company=d.get("company", ""), catalog=catalog,
        warehouse_id=os.environ.get("CITIZENOPS_WAREHOUSE_ID") or d.get("warehouse_id", ""),
        state_schema=d["state_schema"], environments=envs, source_schemas=list(d.get("source_schemas") or []),
        consumers_group=d.get("consumers_group", "account users"),
        consumers_workspace_group=d.get("consumers_workspace_group", "users"),
        llm_endpoint=d.get("llm_endpoint", "databricks-claude-opus-4-6"), language=d.get("language", "en"),
        repo=os.environ.get("CITIZENOPS_REPO") or git.get("repo", ""), branch=git.get("branch", "main"),
        token_secret=git.get("token_secret", "citizenops/github-token"),
        bundle_root=d.get("bundle_root", "/Workspace/Shared/citizenops/.bundles"),
        areas=_list(d.get("areas")), roles=roles,
    )


def load(path: str | os.PathLike | None = None) -> Settings:
    p = path or os.environ.get("CITIZENOPS_CONFIG_FILE")
    if p and Path(p).is_file():
        return from_dict(yaml.safe_load(Path(p).read_text(encoding="utf-8")) or {})
    if os.environ.get("CITIZENOPS_CONFIG"):
        return from_dict(json.loads(os.environ["CITIZENOPS_CONFIG"]))
    raise FileNotFoundError(f"citizenops.yml not found ({p or 'set CITIZENOPS_CONFIG_FILE'})")
