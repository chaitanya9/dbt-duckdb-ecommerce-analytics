select order_date, channel, count(*) as orders, round(sum(order_revenue),2) as revenue
from {{ ref('fct_orders') }} where status = 'completed'
group by 1,2
