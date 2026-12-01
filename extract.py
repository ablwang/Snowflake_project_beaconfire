"""Extract: page through the shop API and return every order.

    python extract.py     # prints how many orders it got

Fill in each function. Keep them separate: later (in the Airflow course) each one becomes its own step.
"""

import os
from collections.abc import Iterator

import requests
from dotenv import load_dotenv
import random
import time

import json
from datetime import datetime, timezone
from pathlib import Path

def make_session(api_key: str) -> requests.Session:
    """Return a requests.Session that sends your key in the X-API-Key header on every request."""
    # TODO
    session = requests.Session()
    session.headers.update({"X-API-Key": api_key})
    return session

RETRAYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
def fetch_page(session: requests.Session, url: str, params: dict, max_retries:int=5, base_delay: float = 1.0, timeout:float = 30.0,) -> dict:
    """GET one page and return its JSON body: {"data": [...orders...], "next_cursor": "..." or null}.

    The API sometimes fails on purpose (HTTP 503), like real APIs do. Your code must survive it:
      - retry errors that may go away on their own (429, 5xx, timeouts, dropped connections),
        waiting a little longer after each failed attempt, and give up after a few tries;
      - do NOT retry errors that will never go away (400, 401, 404, ...): raise an error right away.
    """
    # TODO
    for attempt in range(max_retries + 1):
        try:
            resp = session.get(url, params = params, timeout = timeout)
            if resp.status_code in RETRAYABLE_STATUS_CODES:
                if attempt == max_retries:
                    resp.raise_for_status()
                delay = base_delay * (2**attempt) + random.uniform(0, 0.3)
                print(f"Transient HTTP {resp.status_code}, retrying in {delay:.1f}s...")
                time.sleep(delay)
                continue
            resp.raise_for_status()
            return resp.json()

        except (requests.Timeout, requests.ConnectionError):
            if attempt == max_retries:
                raise
            delay = base_delay * (2**attempt) + random.uniform(0, 0.3)
            print(f"Network error, retrying in {delay:.1f}s...")
            time.sleep(delay)
    raise RuntimeError("Unreachable")
    


def extract_orders(base_url: str, api_key: str, page_size: int = 500, updated_since: str | None = None, ) -> Iterator[dict]:
    """Yield every order from GET {base_url}/api/v1/orders.

    Each order comes with its line items nested inside it. Pages: ask with ?limit=<page_size>, then pass the
    page's next_cursor as ?cursor=... to get the next page, until next_cursor is null.
    """
    # TODO
    url = f"{base_url.rstrip('/')}/api/v1/orders"
    cursor: str | None = None

    with make_session(api_key) as session:
        while True:
            params: dict[str, str | int] = {"limit":page_size}
            if cursor:
                params["cursor"] = cursor
            if updated_since:
                params["updated_since"] = updated_since

            page = fetch_page(session, url, params)
            orders = page.get("data") or []

            for order in orders:
                yield order

            cursor = page.get("next_cursor")
            has_more = page.get("has_more")
            if not cursor or has_more is False or not orders:
                break


if __name__ == "__main__":
    load_dotenv()
    orders = list(extract_orders(os.environ["API_BASE_URL"], os.environ["API_KEY"]))
    print(f"Extracted {len(orders)} orders")
