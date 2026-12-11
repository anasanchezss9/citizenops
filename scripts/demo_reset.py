"""Puts mv_returns back to the start of the demo: flawed in dev, never sent, nothing in staging or production.

The other assets (mv_sales, the Genie space and the dashboard) stay certified, so the catalog shows all three
types. Promotions that ended in ERROR are removed too. The app keeps promotions in memory, so it is stopped
before the state is cleaned and started again at the end.

    python scripts/demo_reset.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from databricks.sdk import WorkspaceClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from demo_assets import BAD_MV, DEV, S  # noqa: E402

from citizenops.sql import Sql, lit  # noqa: E402

APP = os.environ.get("CITIZENOPS_APP_NAME", "citizenops")
NAME = "mv_returns"
KEY = f"metric_views/{NAME}"


def main() -> None:
    w = WorkspaceClient()
    sql = Sql(w, S.warehouse_id)
    T = S.table
    print(f"stopping {APP}")
    w.apps.stop_and_wait(APP)

    errors = [r["id"] for r in sql(f"SELECT id FROM {T('promotions')} WHERE get_json_object(state, '$.status') = 'ERROR'")]
    ids = ", ".join(lit(i) for i in errors) or "''"
    sql(f"DELETE FROM {T('promotions')} WHERE asset_key = {lit(KEY)} OR id IN ({ids})")
    sql(f"DELETE FROM {T('stage_runs')} WHERE asset_key = {lit(KEY)} OR promotion_id IN ({ids}) "
        f"OR (status = 'ERROR' AND n_total = 0) OR coalesce(promotion_id, '') = ''")
    for table in ("deployments", "registry"):
        sql(f"DELETE FROM {T(table)} WHERE asset_key = {lit(KEY)}")
    sql(f"DELETE FROM {T('kv')} WHERE key = {lit('fix:' + DEV.fq(NAME))}")
    print(f"state cleaned ({len(errors)} promotion(s) in ERROR removed)")

    for stage in ("staging", "prod"):
        sql(f"DROP VIEW IF EXISTS {S.env(stage).fq(NAME)}")
    sql(f"CREATE OR REPLACE VIEW {DEV.fq(NAME)} WITH METRICS LANGUAGE YAML AS $$\n{BAD_MV}$$")
    print(f"{NAME}: flawed version back in dev, dropped from staging and production")

    print(f"starting {APP}")
    w.apps.start_and_wait(APP)
    print("ready")


if __name__ == "__main__":
    main()
