select c.customer_id, c.first_name || ' ' || c.last_name as full_name,
       c.email, c.city, c.state, c.segment,
       count(f.order_id) as completed_orders,
       round(coalesce(sum(case when f.status='completed' then f.order_revenue end),0),2) as lifetime_revenue,
       min(case when f.status='completed' then f.order_date end) as first_order_date,
       max(case when f.status='completed' then f.order_date end) as last_order_date
from {{ ref('stg_customers') }} c
left join {{ ref('fct_orders') }} f on f.customer_id = c.customer_id
group by 1,2,3,4,5,6
