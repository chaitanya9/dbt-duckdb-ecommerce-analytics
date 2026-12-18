-- Singular test: fails (returns rows) if any order revenue is negative.
select * from {{ ref('fct_orders') }} where order_revenue < 0
