-- Every trading day, with what changed since the day before and what came after.
select
    ticker,
    date as price_date,
    open,
    high,
    low,
    close,
    volume,
    source,
    (close / lag(close) over days - 1) * 100 as daily_return_pct,
    (lead(close, 3) over days / close - 1) * 100 as next_3_days_return_pct,
    case
        when row_number() over days > 20
            then avg(volume) over (days rows between 20 preceding and 1 preceding)
    end as usual_volume
from {{ source('signaldeck', 'stock_prices') }}
window days as (partition by ticker order by date)
