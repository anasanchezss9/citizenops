"""SQL on a warehouse through the Statement Execution API (works in the app, in a job and on a GitHub runner)."""

from __future__ import annotations

import time

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState


class SqlError(RuntimeError):
    pass


def lit(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("\\", "\\\\").replace("'", "\\'") + "'"


def ident(*parts: str) -> str:
    return ".".join("`" + p.replace("`", "``") + "`" for p in parts)


class Sql:
    def __init__(self, w: WorkspaceClient, warehouse_id: str):
        self.w = w
        self.warehouse_id = warehouse_id

    def __call__(self, statement: str, catalog: str | None = None, schema: str | None = None) -> list[dict]:
        r = self.w.statement_execution.execute_statement(statement=statement, warehouse_id=self.warehouse_id,
                                                         catalog=catalog, schema=schema, wait_timeout="50s")
        while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
            time.sleep(1)
            r = self.w.statement_execution.get_statement(r.statement_id)
        if r.status.state != StatementState.SUCCEEDED:
            msg = r.status.error.message if r.status.error else str(r.status.state)
            raise SqlError(msg)
        if not r.manifest or not r.manifest.schema or not r.manifest.schema.columns:
            return []
        cols = [c.name for c in r.manifest.schema.columns]
        rows = list((r.result.data_array if r.result else None) or [])
        chunk = r.result.next_chunk_index if r.result else None
        while chunk:
            nxt = self.w.statement_execution.get_statement_result_chunk_n(r.statement_id, chunk)
            rows += nxt.data_array or []
            chunk = nxt.next_chunk_index
        return [dict(zip(cols, row)) for row in rows]

    def timed(self, statement: str, **kw) -> tuple[list[dict], float]:
        t0 = time.time()
        rows = self(statement, **kw)
        return rows, round(time.time() - t0, 1)
