{{ config(materialized='incremental', unique_key='order_id',
          incremental_strategy='merge',
          on_schema_change='append_new_columns') }}
-- Incremental: only reprocess orders updated since the last run.
-- merge on unique_key makes late updates / re-runs idempotent.
select order_id, customer_id, order_date, status, channel,
       count(*) as line_count, sum(quantity) as units,
       round(sum(line_revenue), 2) as order_revenue,
       max(order_date) as updated_at
from {{ ref('int_order_lines') }}
{% if is_incremental() %}
where order_date >= (select coalesce(max(updated_at), '1900-01-01') from {{ this }})
{% endif %}
group by 1,2,3,4,5
