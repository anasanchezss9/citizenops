"""Writes dashboards/citizenops_deploys.lvdash.json, the AI/BI dashboard over the CitizenOps state views.

The datasets use unqualified view names; the app bundle sets dataset_catalog and dataset_schema to the state schema,
so the same file works in any workspace.

    python scripts/deploys_dashboard.py
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "dashboards" / "citizenops_deploys.lvdash.json"
PCT = {"type": "number-percent", "decimalPlaces": {"type": "max", "places": 0}}
MIN = {"type": "number-plain", "decimalPlaces": {"type": "max", "places": 1}}


def widget(name, ds, fields, spec, pos):
    return {"widget": {"name": name, "queries": [{"name": "main_query", "query": {
        "datasetName": ds, "fields": [{"name": n, "expression": e} for n, e in fields], "disaggregated": False}}], "spec": spec},
        "position": dict(zip(("x", "y", "width", "height"), pos))}


def counter(name, ds, field, expr, title, pos, fmt=None):
    value = {"fieldName": field, "displayName": title} | ({"format": fmt} if fmt else {})
    return widget(name, ds, [(field, expr)], {"version": 2, "widgetType": "counter", "encodings": {"value": value},
                                              "frame": {"showTitle": True, "title": title}}, pos)


def bar(name, ds, x, y, title, pos, color=None, horizontal=False):
    (xf, xe, xt), (yf, ye, yt) = x, y
    fields = [(xf, xe), (yf, ye)] + ([(color[0], color[1])] if color else [])
    cat = {"fieldName": xf, "scale": {"type": "categorical"}, "displayName": xt}
    qty = {"fieldName": yf, "scale": {"type": "quantitative"}, "displayName": yt}
    enc = {"x": qty, "y": cat} if horizontal else {"x": cat, "y": qty}
    if color:
        enc["color"] = {"fieldName": color[0], "scale": {"type": "categorical"}, "displayName": color[2]}
    return widget(name, ds, fields, {"version": 3, "widgetType": "bar", "encodings": enc,
                                     "frame": {"showTitle": True, "title": title}}, pos)


def dashboard() -> dict:
    datasets = [
        {"name": "ds_promotions", "displayName": "Promotions", "queryLines": ["SELECT * FROM vw_promotions"]},
        {"name": "ds_runs", "displayName": "Stage runs", "queryLines": ["SELECT * FROM vw_stage_runs"]},
        {"name": "ds_failures", "displayName": "Rule failures", "queryLines": ["SELECT * FROM vw_rule_failures WHERE stage = 'staging'"]},
    ]
    filters = {"name": "filters", "displayName": "Filters", "pageType": "PAGE_TYPE_GLOBAL_FILTERS", "layoutVersion": "GRID_V1", "layout": [
        {"widget": {"name": "filter_type", "queries": [
            {"name": f"q_{d['name']}", "query": {"datasetName": d["name"], "fields": [{"name": "asset_type", "expression": "`asset_type`"}],
                                                 "disaggregated": False}} for d in datasets],
            "spec": {"version": 2, "widgetType": "filter-multi-select", "encodings": {"fields": [
                {"fieldName": "asset_type", "displayName": "Asset type", "queryName": f"q_{d['name']}"} for d in datasets]},
                "frame": {"showTitle": True, "title": "Asset type"}}},
         "position": {"x": 0, "y": 0, "width": 2, "height": 2}}]}
    page = {"name": "deploys", "displayName": "Deploys", "pageType": "PAGE_TYPE_CANVAS", "layout": [
        counter("kpi_certified", "ds_promotions", "sum(is_certified)", "SUM(`is_certified`)", "Certified versions", (0, 0, 2, 3)),
        counter("kpi_lead", "ds_promotions", "median(lead_time_minutes)", "MEDIAN(`lead_time_minutes`)",
                "Median minutes from send to certified", (2, 0, 2, 3), MIN),
        counter("kpi_first_pass", "ds_promotions", "avg(first_pass)", "AVG(`first_pass`)", "Passed staging on the first attempt",
                (4, 0, 2, 3), PCT),
        bar("bar_rules", "ds_failures", ("rule", "`rule`", "Rule"), ("count(rule)", "COUNT(`rule`)", "Failures"),
            "Rules that block most often in staging", (0, 3, 3, 6), horizontal=True),
        bar("bar_orch", "ds_runs", ("orchestrator", "`orchestrator`", "Orchestrator"), ("count(stage)", "COUNT(`stage`)", "Stage runs"),
            "Stage runs by orchestrator and result", (3, 3, 3, 6), color=("status", "`status`", "Result")),
        bar("bar_day", "ds_promotions", ("sent_date", "`sent_date`", "Sent on"), ("count(promotion_id)", "COUNT(`promotion_id`)", "Promotions"),
            "Promotions by day and status", (0, 9, 6, 5), color=("status", "`status`", "Status")),
        bar("bar_area", "ds_promotions", ("area", "`area`", "Business area"), ("count(promotion_id)", "COUNT(`promotion_id`)", "Promotions"),
            "Promotions by business area and asset type", (0, 14, 6, 5), color=("asset_type", "`asset_type`", "Asset type")),
    ]}
    return {"datasets": datasets, "pages": [filters, page],
            "uiSettings": {"theme": {"visualizationColors": ["#FF3621", "#1B3139", "#618794", "#FFAB00", "#00A972", "#98102A"],
                                     "widgetHeaderAlignment": "LEFT"}}}


if __name__ == "__main__":
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(dashboard(), indent=2) + "\n")
    print(f"wrote {OUT}")
