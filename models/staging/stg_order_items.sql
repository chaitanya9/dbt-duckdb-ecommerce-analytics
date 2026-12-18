-- Drop orphan items whose order does not exist (referential cleanup in staging).
select i.* from {{ source('raw','raw_order_items') }} i
join {{ ref('stg_orders') }} o on o.order_id = i.order_id
