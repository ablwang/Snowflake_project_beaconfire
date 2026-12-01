"""Example, already written: the simplest way to call the shop API from Python.

    python api_basics.py

Read it and run it before you write extract.py. It gets the first few pages of orders and prints them.
It has no retry: if the API fails on purpose (HTTP 503), it stops with an error. Just run it again.
"""

import os

import requests
from dotenv import load_dotenv

PAGE_SIZE = 5   # orders per page (?limit=)
MAX_PAGES = 3   # stop early: this is only a demo, extract.py gets every page


def get_page(base_url: str, api_key: str, limit: int, cursor: str | None = None) -> dict:
    """One GET request. Returns {"data": [...orders...], "next_cursor": "..." or None}."""
    params = {"limit": limit}
    if cursor:
        params["cursor"] = cursor  # where the previous page ended
    resp = requests.get(
        f"{base_url}/api/v1/orders",
        headers={"X-API-Key": api_key},  # your key goes in this header on every request
        params=params,                    # becomes ?limit=5&cursor=... in the URL
        timeout=30,
    )
    resp.raise_for_status()  # anything but 2xx (401 wrong key, 503 API failure, ...) raises an error
    return resp.json()


if __name__ == "__main__":
    load_dotenv()
    base_url = os.environ["API_BASE_URL"]
    api_key = os.environ["API_KEY"]

    cursor = None
    for page_number in range(1, MAX_PAGES + 1):
        page = get_page(base_url, api_key, PAGE_SIZE, cursor)
        order_ids = [order["order_id"] for order in page["data"]]
        print(f"page {page_number}: {order_ids}  next_cursor={page['next_cursor']}")

        cursor = page["next_cursor"]
        if cursor is None:  # null means this was the last page
            break

    first = page["data"][0]
    print(f"\nOne order ({first['order_id']}) has these fields: {list(first)}")
    print(f"and {len(first['items'])} line item(s) nested in 'items'")
