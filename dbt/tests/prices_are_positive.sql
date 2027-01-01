-- Passes when this finds nothing.
select *
from {{ ref('stg_prices') }}
where close <= 0
