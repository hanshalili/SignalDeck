"""Asking other websites for data, without ever letting a key into an error message or a log."""

import time
from urllib.parse import urlsplit

import requests
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from signaldeck import config


class SourceError(Exception):
    """A source did not send usable data."""


@retry(
    retry=retry_if_exception_type((requests.ConnectionError, requests.Timeout)),
    stop=stop_after_attempt(3),
    wait=wait_exponential(max=10),
    reraise=True,
)
def _send(method: str, url: str, **options) -> requests.Response:
    return requests.request(method, url, timeout=15, **options)


def _json(method: str, url: str, **options) -> dict:
    host = urlsplit(url).netloc
    try:
        response = _send(method, url, **options)
    except requests.RequestException as error:
        # The original error quotes the whole address, and with it the key.
        raise SourceError(f"{host} could not be reached ({type(error).__name__})") from None
    if not response.ok:
        raise SourceError(f"{host} answered {response.status_code}")
    return response.json()


def get_json(url: str, **options) -> dict:
    return _json("GET", url, **options)


def post_json(url: str, **options) -> dict:
    return _json("POST", url, **options)


def alpha_vantage(function: str, **params: str | int) -> dict:
    """One Alpha Vantage request. A free key allows one a second and 25 a day."""
    time.sleep(1.2)
    key = config.ALPHA_VANTAGE_API_KEY
    answer = get_json(
        "https://www.alphavantage.co/query", params={"function": function, **params, "apikey": key}
    )
    # Alpha Vantage reports a used-up limit as a normal answer that holds only a message.
    for field in ("Information", "Note", "Error Message"):
        if field in answer:
            raise SourceError(f"Alpha Vantage: {answer[field].replace(key, '(your key)')}")
    return answer
