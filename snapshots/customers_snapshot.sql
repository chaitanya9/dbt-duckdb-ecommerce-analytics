{% snapshot customers_snapshot %}
{{ config(target_schema='snapshots', unique_key='customer_id',
          strategy='check', check_cols=['city','state','segment']) }}
select customer_id, city, state, segment, updated_at from {{ ref('stg_customers') }}
{% endsnapshot %}
