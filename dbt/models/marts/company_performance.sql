-- One row for each company and trading day. The indicators, signals and recommendations are empty
-- for days on which the pipeline did not run.
select
    prices.ticker,
    companies.sector,
    prices.price_date,
    prices.open,
    prices.high,
    prices.low,
    prices.close,
    prices.volume,
    prices.daily_return_pct,
    indicators.momentum_5d as momentum_5d_pct,
    indicators.momentum_20d as momentum_20d_pct,
    indicators.sma_20,
    indicators.sma_50,
    indicators.rsi_14,
    case
        when indicators.rsi_14 < 30 then 'oversold'
        when indicators.rsi_14 > 70 then 'overbought'
        when indicators.rsi_14 is not null then 'neutral'
    end as rsi_level,
    signals.signal,
    signals.confidence_score as signal_confidence,
    analyses.recommendation as analysis,
    analyses.price_target,
    trades.action as agent_action,
    trades.confidence_score as agent_confidence,
    (companies.analyst_target / prices.close - 1) * 100 as analyst_upside_pct
from {{ ref('stg_prices') }} as prices
left join {{ source('signaldeck', 'processed_features') }} as indicators
    on prices.ticker = indicators.ticker and prices.price_date = indicators.date
left join {{ source('signaldeck', 'signal_history') }} as signals
    on prices.ticker = signals.ticker and prices.price_date = signals.date
left join {{ source('signaldeck', 'llm_analysis') }} as analyses
    on prices.ticker = analyses.ticker and prices.price_date = analyses.date
left join {{ source('signaldeck', 'agent_recommendations') }} as trades
    on prices.ticker = trades.ticker and prices.price_date = trades.date
left join {{ source('signaldeck', 'fundamentals') }} as companies
    on prices.ticker = companies.ticker
