-- Passes when this finds nothing.
{% for model in ['company_performance', 'volatility_analysis'] %}
select
    '{{ model }}' as model,
    ticker,
    price_date
from {{ ref(model) }}
group by ticker, price_date
having count(*) > 1
{{ 'union all' if not loop.last }}
{% endfor %}
