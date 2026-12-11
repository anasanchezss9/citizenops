"""Shared pieces of the asset adapters: context, UC lookups used by several gates, and rules written in plain text."""

from __future__ import annotations

import json
import re
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import Aborted, AlreadyExists

from ..rules import Check, for_type
from ..settings import Settings
from ..sql import Sql, lit
from ..state import State


@dataclass
class Ctx:
    settings: Settings
    w: WorkspaceClient
    sql: Sql
    state: State
    log: Callable[[str], None] = print
    rules: list[dict] = field(default_factory=list)

    @property
    def host(self) -> str:
        return self.w.config.host.rstrip("/")

    def api(self, method: str, path: str, body: dict | None = None, query: dict | None = None):
        return self.w.api_client.do(method, path, body=body, query=query)


def asset_key(folder: str, name: str) -> str:
    return f"{folder}/{name}"


def certification_tags(meta: dict, version: int) -> dict[str, str]:
    """The tags every asset type gets in production: the Unity Catalog certification, owner, area, approver, version."""
    return {"system.certification_status": "certified", "business_owner": meta.get("owner_email") or "",
            "business_area": meta.get("area") or "", "approved_by": meta.get("approved_by") or "",
            "citizenops_version": str(version)}


def tag_workspace_object(ctx: Ctx, entity_type: str, entity_id: str, tags: dict[str, str]) -> None:
    """Workspace entity tag assignments (entity_type geniespaces or dashboards). There is no upsert, so a tag left by a
    previous version is updated, and writes in a row on one object can come back ABORTED (concurrent modification)."""
    base = "/api/2.0/entity-tag-assignments"

    def call(method: str, path: str, body: dict, query: dict | None = None):
        for attempt in range(5):
            try:
                return ctx.api(method, path, body=body, query=query)
            except Aborted:
                if attempt == 4:
                    raise
                time.sleep(1 + attempt)

    for k, v in tags.items():
        if not v:
            continue
        try:
            call("POST", base, {"entity_type": entity_type, "entity_id": entity_id, "tag_key": k, "tag_value": v})
        except AlreadyExists:
            call("PATCH", f"{base}/{entity_type}/{entity_id}/tags/{k}", {"tag_value": v}, {"update_mask": "tag_value"})
        ctx.log(f"$ tag {entity_type}/{entity_id} {k} = {v}")


def object_info(ctx: Ctx, names: list[str]) -> dict[str, dict]:
    """exists / type / certified / comment for catalog.schema.object names (lower-cased keys)."""
    out = {n.lower(): {"exists": False, "type": None, "certified": False, "comment": ""} for n in names}
    by_cat = defaultdict(list)
    for n in names:
        parts = n.split(".")
        if len(parts) == 3 and all(parts):
            by_cat[parts[0]].append(parts)
    for cat, items in by_cat.items():
        cond = " OR ".join(f"(lower(table_schema) = {lit(s.lower())} AND lower(table_name) = {lit(t.lower())})" for _, s, t in items)
        try:
            rows = ctx.sql(f"SELECT table_schema, table_name, table_type, comment FROM `{cat}`.information_schema.tables WHERE {cond}")
            tags = ctx.sql(f"SELECT schema_name, table_name, tag_value FROM `{cat}`.information_schema.table_tags "
                           f"WHERE tag_name = 'system.certification_status' AND ({cond.replace('table_schema', 'schema_name')})")
        except Exception:  # noqa: BLE001
            continue
        cert = {f"{cat}.{r['schema_name']}.{r['table_name']}".lower(): r["tag_value"] == "certified" for r in tags}
        for r in rows:
            k = f"{cat}.{r['table_schema']}.{r['table_name']}".lower()
            out[k] = {"exists": True, "type": r["table_type"], "certified": cert.get(k, False), "comment": r["comment"] or ""}
    return out


def check_dependencies(ctx: Ctx, check: Check, names: list[str], stage: str) -> None:
    """dependencies: everything the asset reads exists in the target and, before production, the promoted assets it
    reads are already in production (approval publishes straight there). governed_sources: it reads only from assets
    promoted to this environment or from certified tables of the source layers."""
    s = ctx.settings
    info = object_info(ctx, names)
    env_location = s.env(stage).location.lower()
    missing = [n for n in names if not info[n.lower()]["exists"]]
    not_in_prod = []
    if stage != "prod" and not missing:
        prod = s.env("prod").location.lower()
        mine = {n: f"{prod}.{n.split('.')[-1]}" for n in names if n.lower().rsplit(".", 1)[0] == env_location}
        prod_info = object_info(ctx, list(mine.values())) if mine else {}
        not_in_prod = [n.split(".")[-1] for n, p in mine.items() if not prod_info[p.lower()]["exists"]]
    if missing:
        check.add("dependencies", False, "d.dependencies_missing", n=len(names), list=", ".join(missing))
    elif not_in_prod:
        check.add("dependencies", False, "d.dependencies_not_in_prod", n=len(names), list=", ".join(not_in_prod))
    else:
        check.add("dependencies", True, "d.dependencies_ok", n=len(names), list="")
    sources = s.certified_sources()
    bad = []
    for n in names:
        parts = n.lower().split(".")
        i = info[n.lower()]
        promoted = len(parts) == 3 and f"{parts[0]}.{parts[1]}" == env_location
        certified_source = len(parts) == 3 and f"{parts[0]}.{parts[1]}" in sources and i["certified"]
        if not (promoted or certified_source):
            bad.append(n)
    check.add("governed_sources", not bad, "d.sources_not_governed" if bad else "d.sources_governed",
              n=len(names), list=", ".join(bad))


def short_error(exc: Exception, limit: int = 180) -> str:
    """First sentence-ish of a SQL error, without the SQLSTATE tail."""
    text = re.sub(r"\s*SQLSTATE:?\s*\w+.*", "", str(exc).strip().splitlines()[0] if str(exc).strip() else "", flags=re.S)
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def _json(text: str) -> dict:
    text = re.sub(r"^```(?:json)?|```$", "", (text or "").strip(), flags=re.M).strip()
    return json.loads(text[text.find("{"): text.rfind("}") + 1])


LANG_NAMES = {"en": "English", "pt": "Brazilian Portuguese", "es": "Spanish"}


def ai_rules(ctx: Ctx, asset_type: str, title: str, definition: str) -> list[dict]:
    """Rules written in plain text by the tech lead, judged by an LLM over the asset definition (ai_query)."""
    out = []
    model = re.sub(r"[^\w.-]", "", ctx.settings.llm_endpoint)
    lang = LANG_NAMES.get(ctx.settings.language, "English")
    for r in for_type(ctx.rules, asset_type):
        if r["kind"] != "ai" or not r["active"]:
            continue
        prompt = (f"You review a {asset_type.replace('_', ' ')} created by a business team before it goes to production.\n"
                  f"Governance rule: {r['criterion']}\nSuggested fix from the rule owner: {r['fix'] or '-'}\n"
                  f"Asset: {title}\nDefinition:\n{definition[:30000]}\n"
                  f'Answer only with JSON: {{"ok": true or false, "detail": "one sentence in {lang} with the evidence", '
                  f'"fix": "one sentence in {lang} on how to fix it, empty if it passed"}}')
        try:
            resp = ctx.sql(f"SELECT ai_query('{model}', {lit(prompt)}) AS r")[0]["r"]
            j = _json(resp)
            ok, detail, fix = bool(j.get("ok")), j.get("detail") or "", j.get("fix") or r["fix"]
        except Exception as exc:  # noqa: BLE001
            ok, detail, fix = False, f"AI rule could not be evaluated: {str(exc)[:160]}", r["fix"]
        res = {"id": r["id"], "ok": ok, "kind": "ai", "name": r["name"], "detail": detail}
        if not ok and fix:
            res["fix"] = fix
        out.append(res)
        ctx.log(f"{'OK  ' if ok else 'FAIL'} [ai] {r['name']}: {detail}")
    return out
