-- How much each price swings, for every day that has 20 daily returns before it.
-- The levels are the ones in signaldeck/analysis/signals.py.
with last_20_days as (
    select
        ticker,
        price_date,
        close,
        count(daily_return_pct) over days as returns,
        stddev_pop(daily_return_pct) over days * sqrt(252) / 100 as volatility,
        avg(close) over days as average_close,
        stddev_pop(close) over days as spread,
        max(close) over days as highest_close
    from {{ ref('stg_prices') }}
    window
        days as (
            partition by ticker order by price_date
            rows between 19 preceding and current row
        )
)

select
    days.ticker,
    companies.sector,
    days.price_date,
    days.close,
    days.volatility,
    case
        when days.volatility > 0.45 then 'very high'
        when days.volatility > 0.25 then 'raised'
        else 'normal'
    end as volatility_level,
    rank() over (
        partition by days.price_date, companies.sector order by days.volatility desc
    ) as rank_in_sector,
    days.average_close - 2 * days.spread as lower_bollinger_band,
    days.average_close + 2 * days.spread as upper_bollinger_band,
    (days.close / days.highest_close - 1) * 100 as below_20_day_high_pct
from last_20_days as days
left join {{ source('signaldeck', 'fundamentals') }} as companies
    on days.ticker = companies.ticker
where days.returns = 20
