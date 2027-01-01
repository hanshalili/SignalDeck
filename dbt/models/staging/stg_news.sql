-- Headlines with their score, from -1 (negative) to 1 (positive).
select
    articles.article_id,
    articles.ticker,
    cast(articles.published_at as date) as published_date,
    articles.title,
    articles.source_name,
    articles.url,
    scores.compound as score,
    scores.label
from {{ source('signaldeck', 'news_articles') }} as articles
inner join {{ source('signaldeck', 'sentiment_scores') }} as scores
    on articles.article_id = scores.article_id
