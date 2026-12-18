-- Dedupe on order_id keeping latest update (idempotent re-loads).
select order_id, customer_id, order_date, lower(status) as status, channel, updated_at
from (select *, row_number() over (partition by order_id order by updated_at desc) as rn
      from {{ source('raw','raw_orders') }})
where rn = 1
