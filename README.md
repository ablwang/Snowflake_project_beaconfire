# Shop orders → Snowflake

Build a small pipeline: pull orders from a web API, load them into Snowflake as they are, then clean them
into tables you can analyze.

```
shop API ──extract.py──▶ output/<batch>.jsonl ──load.py──▶ RAW.<YOU>_ORDERS ──transform.py──▶ CURATED.<YOU>_ORDERS,
                                                                                           <YOU>_ORDER_ITEMS, <YOU>_MONTHLY_REVENUE,
                                                                                           <YOU>_REVENUE_BY_CATEGORY
```

## What you got

| File | What it is |
|---|---|
| `sf_conn.py` | **Done for you.** Connects to Snowflake; run it to check your login |
| `api_basics.py` | **Done for you.** The simplest API calls in Python; read and run it first (see "First requests" below) |
| `extract.py` | Skeleton: page through the API |
| `load.py` | Skeleton: write a batch file and load it into your RAW orders table |
| `transform.py` | Skeleton: build the clean tables |
| `.env.example` | Settings template; copy it to `.env` |

Each skeleton function has a comment saying what it must do. Fill them in; you may add helper functions,
but keep the ones given (same names and arguments).

You were also sent, privately: your **API key** and your Snowflake **private key file** (`<USERNAME>_rsa_key.p8`).
Don't share them, don't commit them, and don't paste them into chat.

## Setup

1. Python 3.10 or newer. In this folder:
   ```bash
   python -m venv .venv
   source .venv/bin/activate        # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```
2. Put your `.p8` file in `~/.snowflake/keys/` (create the folder). On Mac/Linux: `chmod 600` it.
3. `cp .env.example .env`, then in `.env` set `API_KEY` and replace `YOUR_USERNAME` (twice).
4. Check the connection:
   ```bash
   python sf_conn.py
   ```
   You should see `Connected OK as <YOUR_USERNAME> ...`. If not, fix that before writing any code.

## The API

- One endpoint: `GET /api/v1/orders`. Interactive docs: `<API_BASE_URL>/docs` (open it in a browser; it
  lists everything the API accepts and returns, and "Try it out" sends a real request with your key).
- Send your key in the `X-API-Key` header. No key or a wrong key gives `401`.
- Every response is `{"data": [...orders...], "next_cursor": "..." or null, "has_more": true/false}`.

The endpoint takes these query parameters, and **only these**:

| Parameter | What it does | Example |
|---|---|---|
| `limit` | Orders per page, 1–1000 (default 100) | `?limit=500` |
| `cursor` | Where to continue: the `next_cursor` from the previous page | `?limit=500&cursor=aWQ6NTAw` |
| `updated_since` | Only orders with `updated_at` at or after this UTC time | `?updated_since=2026-01-01T00:00:00Z` |

- Pages: ask with `limit`, then pass each page's `next_cursor` back as `cursor` until it is `null`.
- There is **no** `offset`, `page`, sort or filter by other fields. The API ignores parameters it doesn't
  know, without an error: `?offset=100` just gives you the first page again. If a parameter isn't in the
  table (or in `/docs`), it does nothing.
- Orders always come sorted by order number, so paging never skips or repeats an order.
- Each order has its line items nested inside it (`items`).
- The API fails now and then on purpose (`503`), like real APIs do. Your extract must retry and still finish.
- New orders arrive every 2 hours (at :20 past every even UTC hour, 10 orders each time). Rerun your pipeline
  later and watch them show up.

## First requests (warm-up)

Before writing `extract.py`, make a few requests by hand so you know what the API sends back.

1. **From the terminal, with curl.** Load your `.env` into the shell, then ask for 2 orders:
   ```bash
   set -a; source .env; set +a
   ```
   ```bash
   curl -s -H "X-API-Key: $API_KEY" "$API_BASE_URL/api/v1/orders?limit=2" | python -m json.tool
   ```
   Look at the output: `data` is a list of 2 orders, each with its `items`, and `next_cursor` is a string.
   Then add `-i` after `curl` to see the status code and headers, and try a wrong key to see the `401`.
   If you get a `503`, that's the API failing on purpose: run it again.
2. **The same request in Python.** `api_basics.py` is already written: read it, then run
   `python api_basics.py`. It asks for 5 orders at a time (`limit`) and passes each page's `next_cursor`
   back as `cursor` to get the next page, for 3 pages.

`extract.py` is the same thing grown up: keep asking for the next page until `next_cursor` is `null`, and
retry when the API fails instead of stopping.

## Snowflake rules

- Database `SHOP_DB`, two schemas: `RAW` (orders exactly as the API sent them) and `CURATED` (your clean tables).
- **Everything you create is named with your username first**: `SHOP_DB.RAW.WANG_ETHAN_ORDERS`,
  `SHOP_DB.CURATED.WANG_ETHAN_ORDERS`, and the same for your stage and file format. The `name()` helper in
  `sf_conn.py` builds these names; always use it.
- Objects **without** a username (`SHOP_DB.RAW.ORDERS`, ...) are the teacher's: you can read them, not change them.
- Everyone shares the two schemas, so you can see (and break) other people's objects. Only touch your own.
- Warehouse `DE_11_2026_WH` only.

## Run order

```bash
python extract.py       # prints how many orders it got
python load.py          # one new batch in SHOP_DB.RAW.<YOU>_ORDERS
python transform.py     # rebuilds the clean tables from the latest batch
```

`load.py` can run many times: each run adds a new batch. `transform.py` always uses the latest one.
