"""The dashboard. Start it with: streamlit run signaldeck/dashboard.py"""

import json
from datetime import UTC, datetime, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from signaldeck import config, storage
from signaldeck.analysis import events
from signaldeck.storage.tables import TABLES

# Chosen so that colour-blind readers can tell them apart on the dark background that
# .streamlit/config.toml sets.
COMPANY_COLORS = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef"]
RISE, FALL = "#338ced", "#eb6263"
INK, QUIET_INK, GRID = "#efefef", "#9c9c9c", "#333333"

WEEKENDS = [{"bounds": ["sat", "mon"]}]

SIGNAL_MARKS = {"BUY": "▲ Buy", "HOLD": "● Hold", "SELL": "▼ Sell"}


@st.cache_data(ttl=300)
def read(table: str, ticker: str, limit: int = 100, since: str | None = None) -> pd.DataFrame:
    return pd.DataFrame(storage.read(table, ticker, limit, since))


def newest(table: str, ticker: str) -> dict:
    rows = read(table, ticker, limit=1)
    return {} if rows.empty else rows.iloc[0].to_dict()


def prices(ticker: str, days: int) -> pd.DataFrame:
    """The last so many calendar days, oldest first, with the averages a chart needs."""
    table = read("stock_prices", ticker, limit=days + 60)
    if table.empty:
        return table
    table = table.sort_values("date").assign(date=lambda t: pd.to_datetime(t["date"]))
    table["average_20"] = table["close"].rolling(20).mean()
    table["average_50"] = table["close"].rolling(50).mean()
    first = pd.Timestamp(datetime.now(UTC).date() - timedelta(days=days))
    return table[table["date"] >= first]


def mark(word: str | None) -> str:
    return SIGNAL_MARKS.get(str(word).upper(), "-")


def chart(figure: go.Figure, height: int) -> None:
    figure.update_layout(
        height=height,
        margin={"l": 0, "r": 0, "t": 10, "b": 0},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": QUIET_INK, "family": "Source Sans, sans-serif", "size": 13},
        hovermode="x unified",
        legend={"orientation": "h", "y": 1.08, "x": 0},
        xaxis={"showgrid": False, "automargin": True, "rangeslider": {"visible": False}},
        yaxis={"gridcolor": GRID, "automargin": True, "zeroline": False},
    )
    st.plotly_chart(figure, theme=None, config={"displayModeBar": False})


def overview(tickers: list[str]) -> None:
    rows = []
    for ticker in tickers:
        indicators, signal = newest("processed_features", ticker), newest("signal_history", ticker)
        if not indicators or not signal:
            continue
        rows.append(
            {
                "Company": ticker,
                "Last 90 days": prices(ticker, 90)["close"].tolist(),
                "Close": indicators["close"],
                "Day": indicators["daily_return"],
                "Signal": mark(signal["signal"]),
                "Confidence": signal["confidence_score"] * 100,
                "Analysis": mark(newest("llm_analysis", ticker).get("recommendation")),
                "Agent": mark(newest("agent_recommendations", ticker).get("action")),
            }
        )
    st.dataframe(
        rows,
        hide_index=True,
        column_config={
            "Last 90 days": st.column_config.LineChartColumn(width="medium"),
            "Close": st.column_config.NumberColumn(format="$%.2f"),
            "Day": st.column_config.NumberColumn(format="%+.1f%%"),
            "Confidence": st.column_config.NumberColumn(format="%.0f%%"),
        },
    )


def price_tab(ticker: str, days: int) -> None:
    table = prices(ticker, days)
    figure = go.Figure(
        go.Candlestick(
            x=table["date"],
            open=table["open"],
            high=table["high"],
            low=table["low"],
            close=table["close"],
            name="Price",
            increasing={"line": {"color": RISE}, "fillcolor": RISE},
            decreasing={"line": {"color": FALL}, "fillcolor": FALL},
        )
    )
    for days_averaged, color in ((20, INK), (50, QUIET_INK)):
        figure.add_scatter(
            x=table["date"],
            y=table[f"average_{days_averaged}"],
            name=f"{days_averaged}-day average",
            line={"color": color, "width": 2},
        )
    figure.update_yaxes(tickprefix="$")
    figure.update_xaxes(rangebreaks=WEEKENDS)
    chart(figure, height=420)
    st.caption("Shares traded each day")
    volume = go.Figure(go.Bar(x=table["date"], y=table["volume"], marker_color=QUIET_INK))
    volume.update_xaxes(rangebreaks=WEEKENDS)
    chart(volume, height=140)


def reasons_tab(ticker: str) -> None:
    signal, insight = newest("signal_history", ticker), newest("llm_insights", ticker)
    analysis, trade = newest("llm_analysis", ticker), newest("agent_recommendations", ticker)
    left, middle, right = st.columns(3, gap="large")

    left.subheader(f"Signal: {mark(signal.get('signal'))}")
    left.caption("From fixed rules")
    for sentence in signal.get("supporting_reason", "").rstrip(".").split(". "):
        left.markdown(f"- {sentence}")

    middle.subheader(f"Analysis: {mark(analysis.get('recommendation'))}")
    middle.caption(f"Written by {analysis.get('model_used', 'nobody yet')}")
    for observation in json.loads(analysis.get("key_observations") or "[]"):
        middle.markdown(f"- {observation}")
    if pd.notna(analysis.get("price_target")):
        middle.markdown(f"Price target: **\\${analysis['price_target']:.2f}**")

    right.subheader(f"Agent: {mark(trade.get('action'))}")
    lookups = len(json.loads(trade.get("agent_trace") or "[]"))
    right.caption(f"After {lookups} lookups" if lookups else "No language model key, so from rules")
    right.markdown((trade.get("rationale") or "").replace("$", "\\$"))
    for name in ("entry_price", "stop_loss", "take_profit"):
        if pd.notna(trade.get(name)):
            right.markdown(f"{name.replace('_', ' ').capitalize()}: **\\${trade[name]:.2f}**")

    if insight:
        st.divider()
        st.markdown(insight["summary"].replace("$", "\\$"))
        with st.expander("What would change it"):
            st.markdown(insight["bull_case"].replace("$", "\\$"))
            st.markdown(insight["bear_case"].replace("$", "\\$"))


def news_tab(ticker: str) -> None:
    indicators = newest("processed_features", ticker)
    left, right = st.columns(2, gap="large")
    headlines, rises = indicators.get("avg_sentiment_score"), indicators.get("social_bullish_pct")
    left.metric(
        "Average headline score, from -1 to 1",
        "unknown" if pd.isna(headlines) else f"{headlines:+.2f}",
    )
    right.metric("Posts that expect a rise", "unknown" if pd.isna(rises) else f"{rises:.0f}%")

    articles, scores = read("news_articles", ticker), read("sentiment_scores", ticker, limit=1000)
    if not articles.empty and not scores.empty:
        news = articles.merge(scores[["article_id", "compound"]], on="article_id", how="left")
        news["published_at"] = news["published_at"].str[:10]
        news = news[["published_at", "compound", "title"]]
        left.dataframe(news.set_axis(["Day", "Score", "Headline"], axis=1), hide_index=True)
    posts = read("social_signals", ticker, limit=50)
    if not posts.empty:
        posts["expects"] = posts["sentiment_score"].map(
            lambda score: "▲ rise" if score > 0 else "▼ fall" if score < 0 else "-"
        )
        posts = posts[["expects", "content", "source"]]
        right.dataframe(posts.set_axis(["Expects", "Post", "From"], axis=1), hide_index=True)


def figures_tab(ticker: str) -> None:
    company = newest("fundamentals", ticker)
    formats = {
        "Market value": ("market_cap", lambda value: f"${value / 1e12:.2f} tn"),
        "Price / earnings": ("pe_ratio", "{:.1f}".format),
        "Expected price / earnings": ("forward_pe", "{:.1f}".format),
        "Earnings per share": ("eps", "${:.2f}".format),
        "Profit margin": ("profit_margin", "{:.1%}".format),
        "Dividend yield": ("dividend_yield", "{:.1%}".format),
        "Analysts' target": ("analyst_target", "${:.2f}".format),
        "Beta": ("beta", "{:.2f}".format),
        "Highest in a year": ("week52_high", "${:.2f}".format),
        "Lowest in a year": ("week52_low", "${:.2f}".format),
    }
    for place, (name, (column, write)) in zip(st.columns(5) * 2, formats.items(), strict=True):
        value = company.get(column)
        place.metric(name, "unknown" if pd.isna(value) else write(value))


def compare_tab(tickers: list[str], days: int) -> None:
    figure, returns = go.Figure(), {}
    for ticker in tickers:
        table = prices(ticker, days).set_index("date")["close"]
        returns[ticker] = table.pct_change()
        color = COMPANY_COLORS[config.TICKERS.index(ticker) % len(COMPANY_COLORS)]
        figure.add_scatter(
            x=table.index,
            y=table / table.iloc[0] * 100,
            name=ticker,
            line={"color": color, "width": 2},
            hovertemplate="%{y:.1f}",
        )
    st.caption("Every price set to 100 on the first day")
    chart(figure, height=380)
    if len(tickers) > 1:
        st.caption("How closely the daily returns move together: 1 is exactly, 0 is not at all")
        together = pd.DataFrame(returns).corr()
        heatmap = go.Heatmap(
            z=together,
            x=tickers,
            y=tickers,
            zmin=-1,
            zmax=1,
            colorscale=[[0, FALL], [0.5, "#383838"], [1, RISE]],
            texttemplate="%{z:.2f}",
            textfont={"color": INK},
            xgap=2,
            ygap=2,
            hoverinfo="skip",
        )
        figure = go.Figure(heatmap)
        figure.update_yaxes(autorange="reversed")
        chart(figure, height=90 + 45 * len(tickers))


def events_tab(tickers: list[str]) -> None:
    found = [event for ticker in tickers for event in events.find(ticker)]
    if not found:
        st.info("Nothing stood out in the stored days.")
        return
    table = pd.DataFrame(found).sort_values("date", ascending=False)
    table.columns = ["Company", "Day", "What", "Detail"]
    st.dataframe(table, hide_index=True)


def data_tab(ticker: str) -> None:
    table = st.selectbox("Table", list(TABLES))
    st.dataframe(read(table, ticker), hide_index=True)


def main() -> None:
    st.set_page_config(page_title="SignalDeck", layout="wide")
    st.title("SignalDeck")
    st.caption("A learning project. Nothing here is investment advice.")
    ready = [ticker for ticker in config.TICKERS if newest("signal_history", ticker)]
    if not ready:
        st.info("There is no data yet. Run `uv run signaldeck` first, then reload this page.")
        return
    if config.uses_sample_data():
        st.warning("This is made-up sample data. Add an Alpha Vantage key to .env for real prices.")

    with st.sidebar:
        tickers = st.multiselect("Companies", ready, default=ready) or ready
        ticker = st.selectbox("Look closer at", tickers)
        days = st.slider("Days of prices", min_value=30, max_value=140, value=90, step=10)
        if st.button("Load the newest data"):
            st.cache_data.clear()
            st.rerun()

    overview(tickers)
    st.header(ticker)
    names = ["Price", "Why this signal", "News and posts", "Company figures"]
    tabs = st.tabs([*names, "Compare", "Events", "Data"])
    with tabs[0]:
        price_tab(ticker, days)
    with tabs[1]:
        reasons_tab(ticker)
    with tabs[2]:
        news_tab(ticker)
    with tabs[3]:
        figures_tab(ticker)
    with tabs[4]:
        compare_tab(tickers, days)
    with tabs[5]:
        events_tab(tickers)
    with tabs[6]:
        data_tab(ticker)


main()
