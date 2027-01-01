import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from signaldeck import config


@pytest.fixture
def open_dashboard():
    st.cache_data.clear()
    return lambda: AppTest.from_file("../signaldeck/dashboard.py", default_timeout=30).run()


def test_every_tab_opens(sample_data, open_dashboard):
    page = open_dashboard()
    assert not page.exception
    assert [tab.label for tab in page.tabs] == [
        "Price",
        "Why this signal",
        "News and posts",
        "Company figures",
        "Compare",
        "Events",
        "Data",
    ]
    assert "sample data" in page.warning[0].value
    assert not any(metric.value == "unknown" for metric in page.metric)


def test_choosing_another_company(sample_data, open_dashboard):
    page = open_dashboard()
    page.sidebar.selectbox[0].select("MSFT").run()
    assert not page.exception
    assert page.header[0].value == "MSFT"


def test_before_the_first_run(open_dashboard):
    page = open_dashboard()
    assert not page.exception
    assert "Run `uv run signaldeck` first" in page.info[0].value


def test_real_data_has_no_sample_warning(sample_data, open_dashboard, monkeypatch):
    monkeypatch.setattr(config, "ALPHA_VANTAGE_API_KEY", "a-key")
    assert not open_dashboard().warning
