-- Days on which something stood out, and how the price moved in the three trading days after.
-- The limits are the ones in signaldeck/analysis/events.py.
with events as (
    select
        ticker,
        price_date as event_date,
        'big move' as event_type,
        concat(cast(round(daily_return_pct, 1) as string), '% in a day') as detail
    from {{ ref('stg_prices') }}
    where abs(daily_return_pct) >= 3

    union all

    select
        ticker,
        price_date as event_date,
        'heavy trading' as event_type,
        concat(cast(round(volume / usual_volume, 1) as string), ' times the usual volume') as detail
    from {{ ref('stg_prices') }}
    where volume >= 2 * usual_volume

    union all

    select
        ticker,
        published_date as event_date,
        case when score > 0 then 'good headline' else 'bad headline' end as event_type,
        title as detail
    from {{ ref('stg_news') }}
    where abs(score) >= 0.5
)

select
    events.ticker,
    events.event_date,
    events.event_type,
    events.detail,
    prices.close,
    prices.daily_return_pct,
    prices.next_3_days_return_pct
from events
left join {{ ref('stg_prices') }} as prices
    on events.ticker = prices.ticker and events.event_date = prices.price_date
