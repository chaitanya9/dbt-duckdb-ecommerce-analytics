# dbt + DuckDB e-commerce analytics

I built this to practice dbt properly. At work I've mostly done SQL and
Spark pipelines, and dbt kept coming up in job postings, so I wanted a
small project where I could actually use the models, tests and snapshots
instead of just reading about them.

It's a small e-commerce warehouse. Raw customers, orders, order items and
products go in one side, clean tables for reporting come out the other.
It runs on DuckDB on my laptop. I kept the SQL plain on purpose so the
same models should work on Snowflake with a profile change.

The data is sample data I generated. This is not production code, it's a
personal project.

## The problem I was trying to solve

Raw extracts are messy. Duplicate orders, order items pointing at orders
that don't exist, statuses in mixed case like "Completed" and "COMPLETED".
If analysts query that directly, numbers won't match between reports.

So the pipeline cleans first, then builds one row per order and one row
per customer that people can trust.

## How it's laid out

```mermaid
flowchart LR
  A[Raw CSV seeds<br/>customers/orders/items/products] --> B[staging<br/>clean, dedupe, type]
  B --> C[intermediate<br/>int_order_lines]
  C --> D[marts<br/>fct_orders incremental merge]
  C --> E[agg_daily_revenue]
  B --> F[dim_customers]
  D --> F
  B --> G[customers_snapshot<br/>SCD Type 2]
  D -. dbt tests .-> H[unique / not_null /<br/>accepted_values / relationships]
```

Staging does the cleaning. Trimming, lower-casing statuses, removing
duplicate orders with `ROW_NUMBER()` keeping the latest update, dropping
orphan line items.

Intermediate is one model, `int_order_lines`. One row per order line, with
`line_revenue` worked out after discount.

Marts are the tables you'd actually query. `fct_orders` is incremental and
merges on `order_id`. `dim_customers` has lifetime revenue, completed
orders only. `agg_daily_revenue` is what it sounds like.

There's also a snapshot, `customers_snapshot`. That's the SCD Type 2 part.
It tracks city, state and segment changes over time using dbt's `check`
strategy, so you can see what a customer's segment was last month, not
just today.

Tests: unique, not_null, accepted_values, relationships, and one singular
test that revenue is never negative.

The sample data comes from `src/generate_data.py`. It's seeded, so you get
the same data every run. I put in one duplicate order and one orphan item
on purpose, otherwise the cleaning code never actually gets exercised.

## Running it

No installs needed if you just want to see the logic. Python 3 standard
library only:

```bash
python src/run_pipeline.py
python -m unittest discover -s tests -v
```

That runner does the same steps in plain SQL. I wrote it so CI can check
the logic without installing dbt. The dbt project is the real thing
though, the runner is just a test harness.

With actual dbt:

```bash
pip install -r requirements.txt
python src/generate_data.py
cp data/raw/*.csv seeds/
cp profiles.yml.example profiles.yml
DBT_PROFILES_DIR=. dbt seed         # load raw tables first (sources have no DAG edge to seeds)
DBT_PROFILES_DIR=. dbt build        # snapshot + run + test (28 nodes)
DBT_PROFILES_DIR=. dbt docs generate && DBT_PROFILES_DIR=. dbt docs serve
```

Seed first, then build. I got bitten by that order the first time.

## Decisions I made, and why

Incremental merge instead of full refresh for `fct_orders`. Orders change
status after the fact, completed becomes refunded, that kind of thing.
Merge on `order_id` with a watermark filter updates those rows in place,
and re-running the job doesn't create duplicates. The trade-off is you
need a reliable unique key and you have to think about schema changes.
Both are set explicitly in the model.

Dedupe in staging, not in the marts. Then every model downstream sees one
clean grain and the marts stay as simple aggregations. When I first put
dedupe logic in a mart it spread everywhere.

Revenue only counts completed orders in the customer and daily tables.
Cancelled and refunded orders are still in `fct_orders` if anyone needs to
audit them, they just don't inflate revenue.

DuckDB locally, Snowflake-ready SQL. No vendor-specific functions in the
models. To move it to Snowflake I'd install `dbt-snowflake`, change the
profile (type, account, warehouse, role) and point the sources at the raw
database. Incremental merge and snapshots work the same way there.

## Notes / what I learned

The `check` snapshot strategy is easy to start with but it compares every
run, so on a big table I'd want a timestamp column and the `timestamp`
strategy instead. Also learned that dbt schema naming will surprise you
if you don't override `generate_schema_name`, my models landed in schemas
I didn't expect until I added that macro.

Slim CI is the thing I want to try next, `dbt build --select
state:modified+`, so pull requests only build what changed. After that,
source freshness checks and scheduling it from Airflow. And at some point
actually run it against a Snowflake trial account instead of just saying
the SQL is portable.

## Things I can talk through from this

- Why merge + watermark works better than append-only when order statuses change late
- `check` vs `timestamp` snapshot strategy, and where each one breaks
- Which tests belong on keys and grain, and which are business rules
- How I'd run this in production: scheduling, slim CI, freshness checks
