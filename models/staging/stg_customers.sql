select customer_id, trim(first_name) as first_name, trim(last_name) as last_name,
       lower(trim(email)) as email, city, state, segment, updated_at
from {{ source('raw','raw_customers') }}
