select o.order_id, o.customer_id, o.order_date, o.status, o.channel,
       i.product_id, p.product_name, p.category, i.quantity,
       round(i.quantity * i.unit_price * (1 - i.discount_pct), 2) as line_revenue
from {{ ref('stg_orders') }} o
join {{ ref('stg_order_items') }} i on i.order_id = o.order_id
join {{ ref('stg_products') }} p on p.product_id = i.product_id
