"""Demo setup: environment schemas and folders, state tables and the dev assets of the video (BricksStore, fictional).

- mv_sales: passes every rule.
- mv_returns: exposes the customer name (personal data), misses descriptions, synonyms, the percentage format and the
  store region the example AI rule asks for. The AI fix repairs all of it.
- Genie space "BricksStore - Sales" over the dev mv_sales (it can't reach an environment before mv_sales does).
- Dashboard "BricksStore - Sales overview" over the dev mv_sales and the certified source layer.

  DATABRICKS_CONFIG_PROFILE=<profile> .venv/bin/python scripts/demo_assets.py   (after scripts/demo_data.py)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from databricks.sdk import WorkspaceClient  # noqa: E402

from citizenops import settings as settings_mod  # noqa: E402
from citizenops.sql import Sql  # noqa: E402
from citizenops.state import State  # noqa: E402

S = settings_mod.load(ROOT / "src" / "citizenops.yml")
DEV = S.env("dev")
REF = S.source_schemas[0] if "." in S.source_schemas[0] else f"{S.catalog}.{S.source_schemas[0]}"
MV = DEV.fq("mv_sales")

USD = """    format:
      type: currency
      currency_code: USD"""
PCT = """    format:
      type: percentage
      decimal_places:
        type: exact
        places: 1"""

GOOD_MV = f"""version: 1.1

source: {REF}.sales

joins:
  - name: store
    source: {REF}.stores
    "on": source.store_id = store.store_id
  - name: product
    source: {REF}.products
    "on": source.product_id = product.product_id
  - name: customer
    source: {REF}.customers
    "on": source.customer_id = customer.customer_id

comment: "BricksStore sales by month, region, store format, category, channel and loyalty tier. Revenue counts invoiced sales only."

dimensions:
  - name: sale_month
    expr: "DATE_TRUNC('MONTH', source.sale_date)"
    comment: Month of the sale
    display_name: Sale month
    synonyms: [month, period]
  - name: region
    expr: store.region
    comment: US region of the store
    display_name: Region
    synonyms: [store region, area]
  - name: store_format
    expr: store.format
    comment: "Store format: Mall, Street or Outlet"
    display_name: Store format
    synonyms: [format, store type]
  - name: category
    expr: product.category
    comment: Product category
    display_name: Category
    synonyms: [product category, department]
  - name: channel
    expr: source.channel
    comment: "Sales channel: Store, App or Web"
    display_name: Channel
    synonyms: [sales channel]
  - name: loyalty_tier
    expr: customer.loyalty_tier
    comment: Bricks Club loyalty tier of the customer
    display_name: Loyalty tier
    synonyms: [tier, loyalty, customer segment]

measures:
  - name: net_revenue
    expr: "SUM(CASE WHEN source.status = 'INVOICED' THEN source.net_amount END)"
    comment: Revenue after discounts, invoiced sales only, in US dollars
    display_name: Net revenue
    synonyms: [revenue, sales, net sales]
{USD}
  - name: orders
    expr: "COUNT(CASE WHEN source.status = 'INVOICED' THEN 1 END)"
    comment: Invoiced sale items
    display_name: Orders
    synonyms: [items sold, number of sales]
  - name: units_sold
    expr: "SUM(CASE WHEN source.status = 'INVOICED' THEN source.quantity END)"
    comment: Units sold in invoiced sales
    display_name: Units sold
    synonyms: [units, quantity]
  - name: average_ticket
    expr: "AVG(CASE WHEN source.status = 'INVOICED' THEN source.net_amount END)"
    comment: Average net amount per invoiced sale item, in US dollars
    display_name: Average ticket
    synonyms: [average sale, basket value]
{USD}
  - name: discount_rate
    expr: "SUM(source.discount) / SUM(source.gross_amount)"
    comment: Discounts over gross amount
    display_name: Discount rate
    synonyms: [discount, markdown rate]
{PCT}
  - name: cancellation_rate
    expr: "COUNT(CASE WHEN source.status = 'CANCELLED' THEN 1 END) / COUNT(1)"
    comment: Cancelled sale items over all sale items
    display_name: Cancellation rate
    synonyms: [cancellations, cancel rate]
{PCT}
"""

BAD_MV = f"""version: 1.1

source: {REF}.returns

joins:
  - name: product
    source: {REF}.products
    "on": source.product_id = product.product_id
  - name: customer
    source: {REF}.customers
    "on": source.customer_id = customer.customer_id

comment: "BricksStore returns by month, reason, category and customer. Used by the Merchandising team."

dimensions:
  - name: return_month
    expr: "DATE_TRUNC('MONTH', source.return_date)"
    comment: Month of the return
    display_name: Return month
    synonyms: [month]
  - name: reason
    expr: source.reason
    comment: "Return reason: Size, Defect, Changed mind or Late delivery"
    display_name: Reason
  - name: category
    expr: product.category
    display_name: Category
    synonyms: [product category]
  - name: customer_name
    expr: customer.customer_name
    display_name: Customer
    synonyms: [customer, buyer]

measures:
  - name: refunded_amount
    expr: SUM(source.refund_amount)
    comment: Amount refunded to customers, in US dollars
    display_name: Refunded amount
    synonyms: [refunds, refund value]
{USD}
  - name: returns
    expr: COUNT(1)
    display_name: Returns
  - name: defect_share
    expr: "COUNT(CASE WHEN source.reason = 'Defect' THEN 1 END) / COUNT(1)"
    comment: Returns caused by a defect over all returns
    display_name: Defect share
    synonyms: [defect rate]
"""


def hexid(prefix: int, i: int) -> str:
    return f"{prefix:x}{i:031x}"


def genie_space() -> dict:
    qs = ["What was net revenue by region last month?", "Which category has the highest discount rate?",
          "How is the cancellation rate trending?", "Which channel sells the most units?"]
    examples = [
        ("What is net revenue by region?", f"SELECT region, MEASURE(net_revenue) AS net_revenue FROM {MV} GROUP BY ALL ORDER BY net_revenue DESC"),
        ("What was the average ticket by loyalty tier in the last month?",
         f"SELECT loyalty_tier, MEASURE(average_ticket) AS average_ticket FROM {MV} "
         f"WHERE sale_month = (SELECT max(sale_month) FROM {MV}) GROUP BY ALL ORDER BY average_ticket DESC"),
    ]
    bench = [
        ("Total net revenue", f"SELECT MEASURE(net_revenue) FROM {MV}"),
        ("Net revenue by region", f"SELECT region, MEASURE(net_revenue) FROM {MV} GROUP BY ALL"),
        ("Orders by channel", f"SELECT channel, MEASURE(orders) FROM {MV} GROUP BY ALL"),
        ("Discount rate by category", f"SELECT category, MEASURE(discount_rate) FROM {MV} GROUP BY ALL"),
        ("Which region has the highest cancellation rate?",
         f"SELECT region, MEASURE(cancellation_rate) AS r FROM {MV} GROUP BY ALL ORDER BY r DESC LIMIT 1"),
    ]
    return {
        "version": 2,
        "config": {"sample_questions": [{"id": hexid(1, i), "question": [q]} for i, q in enumerate(qs, 1)]},
        "data_sources": {"metric_views": [{"identifier": MV}]},
        "instructions": {
            "text_instructions": [{"id": hexid(3, 1), "content": [
                "You answer the BricksStore sales and merchandising teams about store sales.\n",
                "Revenue means net revenue (after discounts, invoiced sales only). A ticket is one sale item.\n",
                "Always say which measure you used and compare by region when the question is about performance."]}],
            "example_question_sqls": [{"id": hexid(2, i), "question": [q], "sql": [s]} for i, (q, s) in enumerate(examples, 1)],
        },
        "benchmarks": {"questions": [{"id": hexid(4, i), "question": [q], "answer": [{"format": "SQL", "content": [s]}]}
                                     for i, (q, s) in enumerate(bench, 1)]},
    }


def dashboard() -> dict:
    pct = {"type": "number-percent", "decimalPlaces": {"type": "max", "places": 1}}
    usd = {"type": "number-currency", "currencyCode": "USD", "abbreviation": "compact", "decimalPlaces": {"type": "max", "places": 1}}
    w = lambda name, ds, fields, spec, pos: {"widget": {"name": name, "queries": [{"name": "main_query", "query": {  # noqa: E731
        "datasetName": ds, "fields": [{"name": n, "expression": e} for n, e in fields], "disaggregated": False}}], "spec": spec},
        "position": dict(zip(("x", "y", "width", "height"), pos))}
    cat, ref = REF.split(".")
    return {
        "datasets": [
            {"name": "ds_sales", "displayName": "Sales (metric view)", "asset_name": MV, "catalog": DEV.catalog, "schema": DEV.schema},
            {"name": "ds_returns", "displayName": "Returns by reason", "catalog": cat, "schema": ref, "queryLines": [
                "SELECT r.reason, s.region, count(*) AS returns, sum(r.refund_amount) AS refunded ",
                "FROM returns r JOIN stores s ON r.store_id = s.store_id ",
                "GROUP BY r.reason, s.region"]},
        ],
        "pages": [{"name": "filters", "displayName": "Filters", "pageType": "PAGE_TYPE_GLOBAL_FILTERS", "layoutVersion": "GRID_V1", "layout": [
            {"widget": {"name": "filter_region", "queries": [
                {"name": "q_sales", "query": {"datasetName": "ds_sales", "fields": [{"name": "region", "expression": "`region`"}], "disaggregated": False}},
                {"name": "q_returns", "query": {"datasetName": "ds_returns", "fields": [{"name": "region", "expression": "`region`"}], "disaggregated": False}}],
                "spec": {"version": 2, "widgetType": "filter-multi-select", "encodings": {"fields": [
                    {"fieldName": "region", "displayName": "Region", "queryName": "q_sales"},
                    {"fieldName": "region", "displayName": "Region", "queryName": "q_returns"}]},
                         "frame": {"showTitle": True, "title": "Region"}}},
             "position": {"x": 0, "y": 0, "width": 2, "height": 2}}]},
                  {"name": "sales", "displayName": "Sales", "pageType": "PAGE_TYPE_CANVAS", "layout": [
            w("kpi_revenue", "ds_sales", [("measure(net_revenue)", "MEASURE(`net_revenue`)")],
              {"version": 2, "widgetType": "counter", "encodings": {"value": {"fieldName": "measure(net_revenue)", "displayName": "Net revenue", "format": usd}},
               "frame": {"showTitle": True, "title": "Net revenue"}}, (0, 0, 2, 3)),
            w("kpi_orders", "ds_sales", [("measure(orders)", "MEASURE(`orders`)")],
              {"version": 2, "widgetType": "counter", "encodings": {"value": {"fieldName": "measure(orders)", "displayName": "Orders"}},
               "frame": {"showTitle": True, "title": "Orders"}}, (2, 0, 2, 3)),
            w("kpi_discount", "ds_sales", [("measure(discount_rate)", "MEASURE(`discount_rate`)")],
              {"version": 2, "widgetType": "counter", "encodings": {"value": {"fieldName": "measure(discount_rate)", "displayName": "Discount rate", "format": pct}},
               "frame": {"showTitle": True, "title": "Discount rate"}}, (4, 0, 2, 3)),
            w("line_revenue", "ds_sales", [("sale_month", "`sale_month`"), ("measure(net_revenue)", "MEASURE(`net_revenue`)")],
              {"version": 3, "widgetType": "line", "encodings": {
                  "x": {"fieldName": "sale_month", "scale": {"type": "temporal"}, "displayName": "Sale month"},
                  "y": {"fieldName": "measure(net_revenue)", "scale": {"type": "quantitative"}, "displayName": "Net revenue", "format": usd}},
               "frame": {"showTitle": True, "title": "Net revenue by month"}}, (0, 3, 3, 6)),
            w("bar_region", "ds_sales", [("region", "`region`"), ("measure(net_revenue)", "MEASURE(`net_revenue`)")],
              {"version": 3, "widgetType": "bar", "encodings": {
                  "x": {"fieldName": "region", "scale": {"type": "categorical"}, "displayName": "Region"},
                  "y": {"fieldName": "measure(net_revenue)", "scale": {"type": "quantitative"}, "displayName": "Net revenue", "format": usd}},
               "frame": {"showTitle": True, "title": "Net revenue by region"}}, (3, 3, 3, 6)),
            w("bar_returns", "ds_returns", [("reason", "`reason`"), ("sum(returns)", "SUM(`returns`)")],
              {"version": 3, "widgetType": "bar", "encodings": {
                  "x": {"fieldName": "reason", "scale": {"type": "categorical"}, "displayName": "Return reason"},
                  "y": {"fieldName": "sum(returns)", "scale": {"type": "quantitative"}, "displayName": "Returns"}},
               "frame": {"showTitle": True, "title": "Returns by reason"}}, (0, 9, 6, 5)),
        ]}],
        "uiSettings": {"theme": {"visualizationColors": ["#FF3621", "#1B3139", "#618794", "#FFAB00", "#00A972", "#98102A"],
                                 "widgetHeaderAlignment": "LEFT"}},
    }


def upsert_genie(w, folder: str, title: str, description: str, space: dict) -> str:
    body = {"title": title, "warehouse_id": S.warehouse_id, "serialized_space": json.dumps(space, ensure_ascii=False),
            "description": description}
    spaces = w.api_client.do("GET", "/api/2.0/genie/spaces", query={"page_size": 100}).get("spaces") or []
    for sp in spaces:
        if sp.get("title") == title:
            g = w.api_client.do("GET", f"/api/2.0/genie/spaces/{sp['space_id']}")
            if (g.get("parent_path") or "").rstrip("/").endswith(DEV.folder.rstrip("/")):
                w.api_client.do("PATCH", f"/api/2.0/genie/spaces/{sp['space_id']}", body=body)
                return sp["space_id"]
    return w.api_client.do("POST", "/api/2.0/genie/spaces", body={**body, "parent_path": folder})["space_id"]


def upsert_dashboard(w, folder: str, name: str, dash: dict) -> str:
    listing = w.api_client.do("GET", "/api/2.0/workspace/list", query={"path": folder}).get("objects") or []
    did = next((o["resource_id"] for o in listing if o.get("object_type") == "DASHBOARD" and o["path"].endswith(f"/{name}.lvdash.json")), None)
    body = {"display_name": name, "warehouse_id": S.warehouse_id, "serialized_dashboard": json.dumps(dash, ensure_ascii=False)}
    if did:
        w.api_client.do("PATCH", f"/api/2.0/lakeview/dashboards/{did}", body=body)
        return did
    return w.api_client.do("POST", "/api/2.0/lakeview/dashboards", body={**body, "parent_path": folder})["dashboard_id"]


def main() -> None:
    w = WorkspaceClient()
    sql = Sql(w, S.warehouse_id)
    for st in ("dev", "staging", "prod"):
        e = S.env(st)
        sql(f"CREATE SCHEMA IF NOT EXISTS `{e.catalog}`.`{e.schema}` COMMENT 'BricksStore (fictional retailer): {st} environment of CitizenOps'")
        w.workspace.mkdirs(f"/Workspace{e.folder}")
    state = State(S, sql)
    state.ensure()
    state.seed_rules("citizenops-setup")
    print("schemas, folders, state tables and default rules ready")

    for name, text in (("mv_sales", GOOD_MV), ("mv_returns", BAD_MV)):
        sql(f"CREATE OR REPLACE VIEW {DEV.fq(name)} WITH METRICS LANGUAGE YAML AS $$\n{text}$$")
        print(f"dev metric view {DEV.fq(name)}")

    folder = f"/Workspace{DEV.folder}"
    sid = upsert_genie(w, folder, "BricksStore - Sales",
                       "Store sales for the BricksStore sales and merchandising teams: net revenue, orders, units, average "
                       "ticket, discount and cancellation rates by month, region, category, channel and loyalty tier.", genie_space())
    did = upsert_dashboard(w, folder, "BricksStore - Sales overview", dashboard())
    host = w.config.host.rstrip("/")
    print(f"dev Genie space {host}/genie/rooms/{sid}\ndev dashboard {host}/sql/dashboardsv3/{did}")


if __name__ == "__main__":
    main()
