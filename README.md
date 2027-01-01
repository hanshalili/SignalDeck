# SignalDeck

Every weekday, SignalDeck collects prices, headlines, social posts and company figures for a few
stocks, turns them into a buy, hold or sell signal, and shows the reasons on a dashboard.

It is a learning project about data pipelines, not investment advice.

![The dashboard: five companies with their signals, and a price chart for one of them](docs/dashboard.png)

## Try it

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), which also installs Python.

```bash
git clone https://github.com/hanshalili/SignalDeck.git
cd SignalDeck
uv run signaldeck
uv run streamlit run signaldeck/dashboard.py
```

No keys are needed. Without them SignalDeck uses made-up sample data and says so on every screen.
For real data, copy `.env.example` to `.env` and add a free
[Alpha Vantage key](https://www.alphavantage.co/support/#api-key). It allows 25 requests a day, and
a run uses three for each company. With a key, a source that fails is reported and never replaced
by sample data.

## How it works

```mermaid
flowchart LR
    sources["Alpha Vantage<br>NewsAPI<br>Reddit, StockTwits"] --> tables[("Tables in SQLite<br>or BigQuery")]
    tables --> numbers["Indicators<br>and news scores"] --> signal["Signal<br>from three votes"]
    signal --> ai["Explanation, second opinion<br>and research agent"]
    ai --> dashboard["Dashboard"]
    tables --> dbt["dbt models"]
```

Ten steps run in this order, listed in [`steps.py`](signaldeck/steps.py):

| Steps | What they do |
| --- | --- |
| `prices` `news` `social` `fundamentals` | Load each source. Loading the same day again replaces rows. |
| `sentiment` | Scores the headlines that came without a score, using VADER. |
| `indicators` | Works out averages, momentum, RSI and volatility for the newest trading day. |
| `signals` | Lets trend, momentum and sentiment vote. Two votes more for one side make a buy or a sell. |
| `insights` `analysis` | Ask a language model to explain the signal and to give a second opinion on it. |
| `agent` | Lets a model look up prices and headlines with tools before it recommends a trade. |

The signal never comes from a language model. The last three steps show theirs beside it. They use
OpenAI or Claude, whichever has a key, and answer from the same rules when neither does.

To run only some of it: `uv run signaldeck --steps prices indicators signals --tickers AAPL NVDA`.

## Every day, and in the cloud

`docker compose up --build` starts the dashboard at <http://localhost:8501> and Airflow at
<http://localhost:8080>. Airflow prints its password when it starts. Switch on
[`signaldeck_daily`](dags/signaldeck_daily.py) there, and it runs every weekday after the New York
market closes.

With `STORAGE_BACKEND=bigquery` and a Google Cloud project in `.env`, the same tables go to
BigQuery. Three [dbt models](dbt/models/marts) build on them: company performance, volatility, and
what the price did after a day that stood out. Airflow runs them last. To run both by hand:

```bash
gcloud auth application-default login
uv run --extra warehouse signaldeck
uv run --extra warehouse --env-file .env dbt build --project-dir dbt --profiles-dir dbt
```

## Tests

```bash
uv sync --all-extras
uv run pytest
```

The tests need no keys and no network. Replayed answers stand in for Alpha Vantage, Reddit and
StockTwits, a small local server for OpenAI and Claude, and DuckDB for BigQuery. Not tested: the
real services themselves.

## License

[MIT](LICENSE)
