"""Pipeline state in Delta tables, shared by the app, the job and the GitHub runner."""

from __future__ import annotations

import datetime as dt
import json

from . import rules as rules_mod
from .settings import Settings
from .sql import Sql, SqlError, lit

TABLES = {
    "promotions": "id STRING, asset_key STRING, updated_at STRING, state STRING",
    "stage_runs": ("promotion_id STRING, stage STRING, asset_key STRING, asset_type STRING, sha STRING, orchestrator STRING, "
                   "run_ref STRING, started_at STRING, finished_at STRING, status STRING, passed BOOLEAN, n_ok INT, n_total INT, "
                   "object_id STRING, object_name STRING, object_url STRING, results STRING"),
    "deployments": "asset_key STRING, env STRING, object_id STRING, object_name STRING, sha STRING, updated_at STRING",
    "registry": ("asset_key STRING, asset_type STRING, name STRING, title STRING, version INT, status STRING, object_id STRING, "
                 "object_name STRING, object_url STRING, description STRING, owner_email STRING, owner_name STRING, area STRING, "
                 "approved_by STRING, approved_at STRING, sha STRING, certified_at STRING, details STRING"),
    "rules": ("asset_type STRING, id STRING, kind STRING, active BOOLEAN, params STRING, name STRING, criterion STRING, "
              "fix STRING, ord INT, updated_by STRING, updated_at STRING"),
    "kv": "key STRING, value STRING, updated_by STRING, updated_at STRING",
}


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class State:
    def __init__(self, settings: Settings, sql: Sql):
        self.s = settings
        self.sql = sql

    def T(self, name: str) -> str:
        return self.s.table(name)

    def ensure(self) -> None:
        self.sql(f"CREATE SCHEMA IF NOT EXISTS `{self.s.catalog}`.`{self.s.state_schema}`")
        for name, cols in TABLES.items():
            self.sql(f"CREATE TABLE IF NOT EXISTS {self.T(name)} ({cols})")
        try:
            self.ensure_views()
        except SqlError as e:
            # Views owned by another principal (e.g. whoever installed first) are left as they are.
            if "PERMISSION_DENIED" not in str(e):
                raise
            print(f"citizenops: deploys views not updated: {str(e)[:200]}")

    def ensure_views(self) -> None:
        """Flat views over the state for the deploys dashboard (lead time, first-pass rate, rules that block)."""
        from . import i18n
        names = " ".join(f"WHEN asset_type = {lit(t)} AND r.id = {lit(rid)} THEN {lit(i18n.t('en', f'rule.{t}.{rid}.name'))}"
                         for t, items in rules_mod.DEFAULTS.items() for rid, _, _ in items)
        j = lambda path: f"get_json_object(state, '$.{path}')"  # noqa: E731
        self.sql(f"""CREATE OR REPLACE VIEW {self.T('vw_promotions')} AS
            WITH p AS (
              SELECT id AS promotion_id, asset_key, {j('asset_type')} AS asset_type, {j('title')} AS title,
                {j('owner_name')} AS owner_name, {j('area')} AS area, {j('orchestrator')} AS orchestrator,
                CAST({j('attempt')} AS INT) AS attempt, {j('status')} AS status, {j('approval.name')} AS approved_by,
                CAST({j('created_at')} AS TIMESTAMP) AS sent_at, CAST({j('steps.staging.finished')} AS TIMESTAMP) AS staging_at,
                CAST({j('approved_at')} AS TIMESTAMP) AS approved_at, CAST({j('steps.prod.finished')} AS TIMESTAMP) AS prod_at,
                {j('staging.passed')} = 'true' AS staging_passed,
                CAST({j('staging.n_ok')} AS INT) AS staging_ok, CAST({j('staging.n_total')} AS INT) AS staging_total
              FROM {self.T('promotions')})
            SELECT *, CASE WHEN status = 'CERTIFIED' THEN prod_at END AS certified_at,
              CASE WHEN status = 'CERTIFIED' THEN 1 ELSE 0 END AS is_certified,
              CASE WHEN attempt = 1 THEN CASE WHEN staging_passed THEN 1 ELSE 0 END END AS first_pass,
              CASE WHEN status = 'CERTIFIED' THEN round((unix_timestamp(prod_at) - unix_timestamp(sent_at)) / 60.0, 1) END AS lead_time_minutes,
              CASE WHEN approved_at IS NOT NULL THEN round((unix_timestamp(approved_at) - unix_timestamp(staging_at)) / 60.0, 1) END AS approval_wait_minutes,
              to_date(sent_at) AS sent_date
            FROM p""")
        self.sql(f"""CREATE OR REPLACE VIEW {self.T('vw_stage_runs')} AS
            SELECT promotion_id, stage, asset_key, asset_type, orchestrator, status, passed, n_ok, n_total, sha, run_ref, object_name,
              CAST(started_at AS TIMESTAMP) AS started_at, CAST(finished_at AS TIMESTAMP) AS finished_at, finished_at AS finished_iso,
              unix_timestamp(CAST(finished_at AS TIMESTAMP)) - unix_timestamp(CAST(started_at AS TIMESTAMP)) AS seconds,
              transform(filter(from_json(get_json_object(results, '$.rules'), 'array<struct<id:string,ok:boolean,kind:string,name:string>>'),
                               r -> NOT r.ok),
                        r -> CASE WHEN r.kind = 'ai' OR coalesce(r.name, '') <> '' THEN r.name {names} ELSE r.id END) AS failed_rules
            FROM {self.T('stage_runs')} WHERE coalesce(promotion_id, '') <> ''""")
        self.sql(f"""CREATE OR REPLACE VIEW {self.T('vw_rule_failures')} AS
            SELECT promotion_id, stage, asset_key, asset_type, orchestrator, finished_at, rule
            FROM {self.T('vw_stage_runs')} LATERAL VIEW explode(failed_rules) f AS rule""")

    # deployments -------------------------------------------------------------
    def deployment(self, asset_key: str, env: str) -> dict | None:
        rows = self.sql(f"SELECT object_id, object_name, sha, updated_at FROM {self.T('deployments')} "
                        f"WHERE asset_key = {lit(asset_key)} AND env = {lit(env)}")
        return rows[0] if rows else None

    def save_deployment(self, asset_key: str, env: str, object_id: str, object_name: str, sha: str) -> None:
        self.sql(f"MERGE INTO {self.T('deployments')} t USING (SELECT {lit(asset_key)} AS asset_key, {lit(env)} AS env, "
                 f"{lit(object_id)} AS object_id, {lit(object_name)} AS object_name, {lit(sha)} AS sha, {lit(now())} AS updated_at) s "
                 "ON t.asset_key = s.asset_key AND t.env = s.env WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *")

    # stage runs --------------------------------------------------------------
    def record_run(self, r: dict) -> None:
        cols = ["promotion_id", "stage", "asset_key", "asset_type", "sha", "orchestrator", "run_ref", "started_at",
                "finished_at", "status", "passed", "n_ok", "n_total", "object_id", "object_name", "object_url"]
        vals = ", ".join(lit(r.get(c)) for c in cols)
        self.sql(f"INSERT INTO {self.T('stage_runs')} VALUES ({vals}, {lit(json.dumps(r.get('results') or {}, ensure_ascii=False))})")

    def stage_run(self, promotion_id: str, stage: str) -> dict | None:
        rows = self.sql(f"SELECT * FROM {self.T('stage_runs')} WHERE promotion_id = {lit(promotion_id)} AND stage = {lit(stage)} "
                        "ORDER BY finished_at DESC LIMIT 1")
        if not rows:
            return None
        r = rows[0]
        r["passed"] = str(r["passed"]).lower() == "true"
        r["n_ok"], r["n_total"] = int(r["n_ok"] or 0), int(r["n_total"] or 0)
        r["results"] = json.loads(r["results"] or "{}")
        return r

    # promotions (written by the app, read here for owner and approval) ------
    def promotion(self, promotion_id: str) -> dict:
        rows = self.sql(f"SELECT state FROM {self.T('promotions')} WHERE id = {lit(promotion_id)}")
        return json.loads(rows[0]["state"]) if rows else {}

    def save_promotion(self, p: dict) -> None:
        self.sql(f"MERGE INTO {self.T('promotions')} t USING (SELECT {lit(p['id'])} AS id, {lit(p['asset_key'])} AS asset_key, "
                 f"{lit(now())} AS updated_at, {lit(json.dumps(p, ensure_ascii=False))} AS state) s "
                 "ON t.id = s.id WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *")

    def promotions(self, limit: int = 200) -> list[dict]:
        rows = self.sql(f"SELECT state FROM {self.T('promotions')} ORDER BY updated_at DESC LIMIT {int(limit)}")
        return [json.loads(r["state"]) for r in rows]

    # registry ----------------------------------------------------------------
    def next_version(self, asset_key: str) -> int:
        rows = self.sql(f"SELECT max(version) AS v FROM {self.T('registry')} WHERE asset_key = {lit(asset_key)}")
        return int(rows[0]["v"] or 0) + 1 if rows else 1

    def register(self, r: dict) -> None:
        self.sql(f"UPDATE {self.T('registry')} SET status = 'superseded' WHERE asset_key = {lit(r['asset_key'])} AND status = 'certified'")
        cols = ["asset_key", "asset_type", "name", "title", "version", "status", "object_id", "object_name", "object_url",
                "description", "owner_email", "owner_name", "area", "approved_by", "approved_at", "sha", "certified_at"]
        vals = ", ".join(lit(r.get(c)) for c in cols)
        self.sql(f"INSERT INTO {self.T('registry')} VALUES ({vals}, {lit(json.dumps(r.get('details') or {}, ensure_ascii=False))})")

    def registry(self) -> list[dict]:
        rows = self.sql(f"SELECT * FROM {self.T('registry')} WHERE status = 'certified' ORDER BY certified_at DESC")
        for r in rows:
            r["version"] = int(r["version"] or 0)
            r["details"] = json.loads(r["details"] or "{}")
        return rows

    # rules -------------------------------------------------------------------
    def rules(self) -> list[dict]:
        try:
            rows = self.sql(f"SELECT * FROM {self.T('rules')}")
        except Exception:  # noqa: BLE001
            rows = []
        saved = {(r["asset_type"], r["id"]): r for r in rows}
        out = []
        for d in rules_mod.defaults():
            r = saved.pop((d["asset_type"], d["id"]), None)
            if r is None:
                if rows and d["kind"] == "ai":
                    continue
                out.append(d)
                continue
            out.append(self._row(r))
        out += [self._row(r) for r in saved.values()]
        return sorted(out, key=lambda r: (rules_mod.ASSET_TYPES.index(r["asset_type"]) if r["asset_type"] in rules_mod.ASSET_TYPES else 9,
                                          r["ord"], r["id"]))

    @staticmethod
    def _row(r: dict) -> dict:
        return {"asset_type": r["asset_type"], "id": r["id"], "kind": r["kind"], "active": str(r["active"]).lower() == "true",
                "params": json.loads(r["params"] or "{}"), "name": r.get("name") or "", "criterion": r.get("criterion") or "",
                "fix": r.get("fix") or "", "ord": int(r.get("ord") or 0), "updated_by": r.get("updated_by") or "",
                "updated_at": r.get("updated_at") or ""}

    def save_rule(self, r: dict, who: str) -> None:
        self.sql(f"MERGE INTO {self.T('rules')} t USING (SELECT {lit(r['asset_type'])} AS asset_type, {lit(r['id'])} AS id, "
                 f"{lit(r['kind'])} AS kind, {lit(bool(r['active']))} AS active, {lit(json.dumps(r.get('params') or {}, ensure_ascii=False))} AS params, "
                 f"{lit(r.get('name') or '')} AS name, {lit(r.get('criterion') or '')} AS criterion, {lit(r.get('fix') or '')} AS fix, "
                 f"{int(r.get('ord') or 0)} AS ord, {lit(who)} AS updated_by, {lit(now())} AS updated_at) s "
                 "ON t.asset_type = s.asset_type AND t.id = s.id WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *")

    def delete_rule(self, asset_type: str, rid: str) -> None:
        self.sql(f"DELETE FROM {self.T('rules')} WHERE asset_type = {lit(asset_type)} AND id = {lit(rid)}")

    # app settings --------------------------------------------------------------
    def get(self, key: str, default: str = "") -> str:
        rows = self.sql(f"SELECT value FROM {self.T('kv')} WHERE key = {lit(key)}")
        return rows[0]["value"] if rows else default

    def put(self, key: str, value: str, who: str) -> None:
        self.sql(f"MERGE INTO {self.T('kv')} t USING (SELECT {lit(key)} AS key, {lit(value)} AS value, {lit(who)} AS updated_by, "
                 f"{lit(now())} AS updated_at) s ON t.key = s.key WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *")

    def seed_rules(self, who: str) -> None:
        if self.sql(f"SELECT count(*) AS n FROM {self.T('rules')}")[0]["n"] not in ("0", 0):
            return
        for r in rules_mod.defaults():
            self.save_rule(r, who)
