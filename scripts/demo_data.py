"""Source layer of the demo: BricksStore, a fictional US retailer. Certified tables with keys, comments and PII tags.

  DATABRICKS_CONFIG_PROFILE=<profile> .venv/bin/python scripts/demo_data.py

Deterministic SQL (hashes), no real data. The tables land in the first schema of source_schemas in citizenops.yml.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from databricks.sdk import WorkspaceClient  # noqa: E402

from citizenops import settings as settings_mod  # noqa: E402
from citizenops.sql import Sql  # noqa: E402

S = settings_mod.load(ROOT / "src" / "citizenops.yml")
SRC = S.source_schemas[0] if "." in S.source_schemas[0] else f"{S.catalog}.{S.source_schemas[0]}"

CITY = "array('Boston','New York','Philadelphia','Atlanta','Miami','Charlotte','Chicago','Minneapolis','Columbus','Dallas','Phoenix','Houston','Seattle','San Francisco','Denver','Los Angeles')"
STATE = "array('MA','NY','PA','GA','FL','NC','IL','MN','OH','TX','AZ','TX','WA','CA','CO','CA')"
REGION = "array('Northeast','Northeast','Northeast','Southeast','Southeast','Southeast','Midwest','Midwest','Midwest','Southwest','Southwest','Southwest','West','West','West','West')"
FIRST = "array('Olivia','Liam','Emma','Noah','Ava','James','Sophia','Lucas','Mia','Ethan','Isabella','Mason','Harper','Logan','Amelia','Elijah')"
LAST = "array('Smith','Johnson','Garcia','Brown','Miller','Davis','Martinez','Lopez','Wilson','Anderson','Taylor','Thomas','Moore','Lee','Clark','Lewis')"
PRICE = "(20 + abs(hash({p},'p')) % 480)"
PROD = "(1 + abs(hash(id,'pr')) % 300)"

# name -> (comment, select, {column: comment}, primary key, [(column, parent table, parent column)])
TABLES = {
    "stores": (
        "BricksStore physical stores, one row per store.",
        f"""SELECT CAST(id AS BIGINT) AS store_id,
              concat('BricksStore ', element_at({CITY}, CAST(abs(hash(id,'c')) % 16 AS INT) + 1), ' #', CAST(id AS STRING)) AS store_name,
              element_at({CITY}, CAST(abs(hash(id,'c')) % 16 AS INT) + 1) AS city,
              element_at({STATE}, CAST(abs(hash(id,'c')) % 16 AS INT) + 1) AS state,
              element_at({REGION}, CAST(abs(hash(id,'c')) % 16 AS INT) + 1) AS region,
              element_at(array('Mall','Street','Outlet'), CAST(abs(hash(id,'f')) % 3 AS INT) + 1) AS format,
              date_add(DATE'2014-01-01', CAST(abs(hash(id,'d')) % 3900 AS INT)) AS opened_on
            FROM range(1, 41)""",
        {"store_id": "Store identifier", "store_name": "Commercial name of the store", "city": "City of the store",
         "state": "US state of the store (two-letter code)", "region": "US region: Northeast, Southeast, Midwest, Southwest or West",
         "format": "Store format: Mall, Street or Outlet", "opened_on": "Opening date of the store"},
        "store_id", []),
    "products": (
        "Catalog of products sold by BricksStore.",
        f"""SELECT CAST(id AS BIGINT) AS product_id,
              concat(element_at(array('T-shirt','Jeans','Dress','Sneakers','Sandals','Bed sheet set','Bath towel','Perfume','Moisturizer','Jacket'), CAST(id % 10 AS INT) + 1), ' Bricks ', CAST(id AS STRING)) AS product_name,
              element_at(array('Women''s apparel','Men''s apparel','Women''s apparel','Footwear','Footwear','Home','Home','Beauty','Beauty','Men''s apparel'), CAST(id % 10 AS INT) + 1) AS category,
              CAST({PRICE.format(p='id')} AS DECIMAL(10,2)) AS list_price
            FROM range(1, 301)""",
        {"product_id": "Product identifier", "product_name": "Product name",
         "category": "Category: Women's apparel, Men's apparel, Footwear, Home or Beauty", "list_price": "List price in US dollars"},
        "product_id", []),
    "customers": (
        "Identified BricksStore customers and their Bricks Club loyalty tier.",
        f"""SELECT CAST(id AS BIGINT) AS customer_id,
              concat(element_at({FIRST}, CAST(abs(hash(id,'fn')) % 16 AS INT) + 1), ' ', element_at({LAST}, CAST(abs(hash(id,'ln')) % 16 AS INT) + 1)) AS customer_name,
              lower(concat(element_at({FIRST}, CAST(abs(hash(id,'fn')) % 16 AS INT) + 1), '.', element_at({LAST}, CAST(abs(hash(id,'ln')) % 16 AS INT) + 1), CAST(id AS STRING), '@example.com')) AS email,
              element_at(array('Gold','Silver','Silver','None','None','None'), CAST(abs(hash(id,'s')) % 6 AS INT) + 1) AS loyalty_tier,
              element_at({STATE}, CAST(abs(hash(id,'u')) % 16 AS INT) + 1) AS state,
              date_add(DATE'2018-01-01', CAST(abs(hash(id,'cd')) % 3200 AS INT)) AS signup_date
            FROM range(1, 5001)""",
        {"customer_id": "Customer identifier", "customer_name": "Full name of the customer (personal data)",
         "email": "Email of the customer (personal data)", "loyalty_tier": "Bricks Club loyalty tier: Gold, Silver or None",
         "state": "US state of the customer", "signup_date": "Date the customer signed up"},
        "customer_id", []),
    "sales": (
        "Items sold, one row per sale item. Includes cancelled sales, flagged by the status column.",
        f"""SELECT CAST(id AS BIGINT) AS sale_id,
              date_add(DATE'2025-01-01', CAST(abs(hash(id,'dt')) % 699 AS INT)) AS sale_date,
              CAST(1 + abs(hash(id,'l')) % 40 AS BIGINT) AS store_id,
              CAST({PROD} AS BIGINT) AS product_id,
              CAST(1 + abs(hash(id,'cl')) % 5000 AS BIGINT) AS customer_id,
              element_at(array('Store','Store','Store','App','Web'), CAST(abs(hash(id,'ch')) % 5 AS INT) + 1) AS channel,
              CAST(1 + abs(hash(id,'q')) % 4 AS INT) AS quantity,
              CAST((1 + abs(hash(id,'q')) % 4) * {PRICE.format(p=PROD)} AS DECIMAL(12,2)) AS gross_amount,
              CAST((1 + abs(hash(id,'q')) % 4) * {PRICE.format(p=PROD)} * (abs(hash(id,'ds')) % 25) / 100 AS DECIMAL(12,2)) AS discount,
              CAST((1 + abs(hash(id,'q')) % 4) * {PRICE.format(p=PROD)} * (100 - abs(hash(id,'ds')) % 25) / 100 AS DECIMAL(12,2)) AS net_amount,
              CASE WHEN abs(hash(id,'st')) % 100 < 8 THEN 'CANCELLED' ELSE 'INVOICED' END AS status
            FROM range(1, 200001)""",
        {"sale_id": "Sale item identifier", "sale_date": "Date of the sale", "store_id": "Store of the sale (stores)",
         "product_id": "Product sold (products)", "customer_id": "Customer (customers)", "channel": "Sales channel: Store, App or Web",
         "quantity": "Units sold", "gross_amount": "Amount before discount, in US dollars", "discount": "Discount granted, in US dollars",
         "net_amount": "Amount after discount, in US dollars", "status": "Sale status: INVOICED or CANCELLED"},
        "sale_id", [("store_id", "stores", "store_id"), ("product_id", "products", "product_id"), ("customer_id", "customers", "customer_id")]),
    "returns": (
        "Returned sale items, one row per return.",
        """SELECT CAST(row_number() OVER (ORDER BY s.sale_id) AS BIGINT) AS return_id, s.sale_id, s.store_id, s.product_id, s.customer_id,
              date_add(s.sale_date, CAST(1 + abs(hash(s.sale_id,'dv')) % 20 AS INT)) AS return_date,
              s.quantity AS units, s.net_amount AS refund_amount,
              element_at(array('Size','Defect','Changed mind','Late delivery'), CAST(abs(hash(s.sale_id,'m')) % 4 AS INT) + 1) AS reason
            FROM {src}.sales s
            WHERE s.status = 'INVOICED' AND abs(hash(s.sale_id,'dev')) % 100 < 5""",
        {"return_id": "Return identifier", "sale_id": "Sale item returned (sales)", "store_id": "Store that took the return (stores)",
         "product_id": "Product returned (products)", "customer_id": "Customer who returned it (customers)",
         "return_date": "Date of the return", "units": "Units returned", "refund_amount": "Amount refunded to the customer, in US dollars",
         "reason": "Return reason: Size, Defect, Changed mind or Late delivery"},
        "return_id", [("sale_id", "sales", "sale_id"), ("store_id", "stores", "store_id"), ("product_id", "products", "product_id"),
                      ("customer_id", "customers", "customer_id")]),
}
PII = {"customers": {"customer_name": "class.name", "email": "class.email_address"}}


def main() -> None:
    w = WorkspaceClient()
    sql = Sql(w, S.warehouse_id)
    cat, sch = SRC.split(".")
    sql(f"CREATE SCHEMA IF NOT EXISTS `{cat}`.`{sch}` COMMENT 'BricksStore (fictional retailer): certified source layer'")
    only = sys.argv[1:] or list(TABLES)
    for name in reversed(TABLES):
        if name in only:
            sql(f"DROP TABLE IF EXISTS {SRC}.{name}")
    for name, (comment, select, cols, pk, fks) in TABLES.items():
        if name not in only:
            continue
        t = f"{SRC}.{name}"
        sql(f"CREATE TABLE {t} COMMENT {lit(comment)} AS {select.format(src=SRC)}")
        for col, desc in cols.items():
            sql(f"ALTER TABLE {t} ALTER COLUMN {col} COMMENT {lit(desc)}")
        sql(f"ALTER TABLE {t} ALTER COLUMN {pk} SET NOT NULL")
        sql(f"ALTER TABLE {t} ADD CONSTRAINT {name}_pk PRIMARY KEY ({pk})")
        for col, parent, pcol in fks:
            sql(f"ALTER TABLE {t} ADD CONSTRAINT {name}_{col}_fk FOREIGN KEY ({col}) REFERENCES {SRC}.{parent} ({pcol})")
        for col, tag in PII.get(name, {}).items():
            sql(f"SET TAG ON COLUMN {t}.{col} `{tag}`")
        sql(f"SET TAG ON TABLE {t} `system.certification_status` = `certified`")
        n = sql(f"SELECT COUNT(*) AS n FROM {t}")[0]["n"]
        print(f"{t}: {n} rows, certified")
    sql(f"GRANT USE SCHEMA, SELECT ON SCHEMA `{cat}`.`{sch}` TO `{S.consumers_group}`")


def lit(s: str) -> str:
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


if __name__ == "__main__":
    main()
