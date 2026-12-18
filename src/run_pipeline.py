"""Fallback runner: executes the same medallion logic as the dbt models,
using only the Python standard library (sqlite3). Use this to verify the
project end-to-end without installing dbt. With dbt installed, prefer:
    dbt seed && dbt snapshot && dbt run && dbt test
The SQL below mirrors models/ (staging -> intermediate -> marts) and is
written in portable SQL that also runs on DuckDB / Snowflake with minor
dialect changes (documented in README)."""
import csv, sqlite3, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from generate_data import generate  # noqa: E402

DDL = {
"raw_customers": "customer_id INT, first_name TEXT, last_name TEXT, email TEXT, city TEXT, state TEXT, segment TEXT, updated_at TEXT",
"raw_orders": "order_id INT, customer_id INT, order_date TEXT, status TEXT, channel TEXT, updated_at TEXT",
"raw_order_items": "order_item_id INT, order_id INT, product_id INT, quantity INT, unit_price REAL, discount_pct REAL",
"raw_products": "product_id INT, product_name TEXT, category TEXT, list_price REAL",
}

TRANSFORMS = [
# ---- staging: clean, type, dedupe (mirrors models/staging/*) ----
"""CREATE TABLE stg_customers AS
   SELECT customer_id, TRIM(first_name) AS first_name, TRIM(last_name) AS last_name,
          LOWER(TRIM(email)) AS email, city, state, segment, updated_at
   FROM raw_customers""",
"""CREATE TABLE stg_orders AS
   SELECT order_id, customer_id, order_date, LOWER(status) AS status, channel, updated_at
   FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY updated_at DESC) AS rn
         FROM raw_orders) WHERE rn = 1""",
"""CREATE TABLE stg_order_items AS
   SELECT i.* FROM raw_order_items i JOIN stg_orders o ON o.order_id = i.order_id""",
"""CREATE TABLE stg_products AS SELECT * FROM raw_products""",
# ---- intermediate: join + line revenue (mirrors models/intermediate/*) ----
"""CREATE TABLE int_order_lines AS
   SELECT o.order_id, o.customer_id, o.order_date, o.status, o.channel,
          i.product_id, p.product_name, p.category, i.quantity,
          ROUND(i.quantity * i.unit_price * (1 - i.discount_pct), 2) AS line_revenue
   FROM stg_orders o
   JOIN stg_order_items i ON i.order_id = o.order_id
   JOIN stg_products p ON p.product_id = i.product_id""",
# ---- marts (mirrors models/marts/*) ----
"""CREATE TABLE fct_orders AS
   SELECT order_id, customer_id, order_date, status, channel,
          COUNT(*) AS line_count, SUM(quantity) AS units,
          ROUND(SUM(line_revenue), 2) AS order_revenue
   FROM int_order_lines GROUP BY 1,2,3,4,5""",
"""CREATE TABLE dim_customers AS
   SELECT c.customer_id, c.first_name || ' ' || c.last_name AS full_name,
          c.email, c.city, c.state, c.segment,
          COUNT(f.order_id) AS completed_orders,
          ROUND(COALESCE(SUM(CASE WHEN f.status='completed' THEN f.order_revenue END),0),2) AS lifetime_revenue,
          MIN(CASE WHEN f.status='completed' THEN f.order_date END) AS first_order_date,
          MAX(CASE WHEN f.status='completed' THEN f.order_date END) AS last_order_date
   FROM stg_customers c LEFT JOIN fct_orders f ON f.customer_id = c.customer_id
   GROUP BY 1,2,3,4,5,6""",
"""CREATE TABLE agg_daily_revenue AS
   SELECT order_date, channel, COUNT(*) AS orders,
          ROUND(SUM(order_revenue),2) AS revenue
   FROM fct_orders WHERE status='completed' GROUP BY 1,2 ORDER BY 1,2""",
"""CREATE TABLE agg_category_revenue AS
   SELECT category, COUNT(DISTINCT order_id) AS orders, SUM(quantity) AS units,
          ROUND(SUM(line_revenue),2) AS revenue
   FROM int_order_lines WHERE status='completed' GROUP BY 1 ORDER BY revenue DESC""",
]

QUALITY_CHECKS = [
    ("fct_orders.order_id unique",
     "SELECT COUNT(*) FROM (SELECT order_id FROM fct_orders GROUP BY 1 HAVING COUNT(*)>1)"),
    ("fct_orders.customer_id not null",
     "SELECT COUNT(*) FROM fct_orders WHERE customer_id IS NULL"),
    ("fct_orders revenue >= 0",
     "SELECT COUNT(*) FROM fct_orders WHERE order_revenue < 0"),
    ("dim_customers.customer_id unique",
     "SELECT COUNT(*) FROM (SELECT customer_id FROM dim_customers GROUP BY 1 HAVING COUNT(*)>1)"),
    ("orphan order items removed in staging",
     "SELECT COUNT(*) FROM stg_order_items i LEFT JOIN stg_orders o ON o.order_id=i.order_id WHERE o.order_id IS NULL"),
    ("status accepted values",
     "SELECT COUNT(*) FROM fct_orders WHERE status NOT IN ('completed','cancelled','refunded')"),
]

def load_csv(con, table, path):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    con.execute(f"CREATE TABLE {table} ({DDL[table]})")
    cols = list(rows[0].keys())
    con.executemany(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?'*len(cols))})",
                    [[r[c] for c in cols] for r in rows])

def scd2_snapshot(con, as_of="2026-04-01"):
    """SCD Type 2 for customer segment/city (mirrors snapshots/customers_snapshot.sql).
    Simulates one change batch: 3 customers move city / change segment."""
    con.execute("""CREATE TABLE customers_snapshot (
        customer_id INT, city TEXT, state TEXT, segment TEXT,
        dbt_valid_from TEXT, dbt_valid_to TEXT, is_current INT)""")
    con.execute("""INSERT INTO customers_snapshot
        SELECT customer_id, city, state, segment, '2026-01-01', NULL, 1 FROM stg_customers""")
    changes = [(1, "Round Rock", "TX", "business"), (2, "Austin", "TX", "business"),
               (3, "Houston", "TX", "consumer")]
    for cid, city, state, seg in changes:
        con.execute("UPDATE customers_snapshot SET dbt_valid_to=?, is_current=0 "
                    "WHERE customer_id=? AND is_current=1", (as_of, cid))
        con.execute("INSERT INTO customers_snapshot VALUES (?,?,?,?,?,NULL,1)",
                    (cid, city, state, seg, as_of))
    return len(changes)

def run(db_path=None):
    counts = generate(ROOT / "data" / "raw")
    con = sqlite3.connect(db_path or ":memory:")
    for table in DDL:
        load_csv(con, table, ROOT / "data" / "raw" / f"{table}.csv")
    for sql in TRANSFORMS:
        con.execute(sql)
    changed = scd2_snapshot(con)
    results = {}
    for name, sql in QUALITY_CHECKS:
        failures = con.execute(sql).fetchone()[0]
        results[name] = failures
        assert failures == 0, f"quality check failed: {name} ({failures} bad rows)"
    summary = {
        "raw": counts,
        "fct_orders": con.execute("SELECT COUNT(*) FROM fct_orders").fetchone()[0],
        "completed_revenue": con.execute(
            "SELECT ROUND(SUM(order_revenue),2) FROM fct_orders WHERE status='completed'").fetchone()[0],
        "dim_customers": con.execute("SELECT COUNT(*) FROM dim_customers").fetchone()[0],
        "scd2_changed_customers": changed,
        "scd2_total_rows": con.execute("SELECT COUNT(*) FROM customers_snapshot").fetchone()[0],
        "top_category": con.execute(
            "SELECT category, revenue FROM agg_category_revenue LIMIT 1").fetchone(),
        "quality_checks_passed": len(results),
    }
    con.close()
    return summary

if __name__ == "__main__":
    s = run(ROOT / "ecommerce.duckdb.sqlite")
    print("Pipeline OK")
    for k, v in s.items():
        print(f"  {k}: {v}")
