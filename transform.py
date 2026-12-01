"""Transform: build clean tables in SHOP_DB.CURATED from the latest batch in your RAW orders table.

    python transform.py

Rules for every function:
  - Use only the LATEST batch in RAW_ORDERS (each batch is already a full copy of all orders).
  - Rebuild the table with CREATE OR REPLACE TABLE ... AS SELECT ..., so running it again gives the same result.
  - The SQL runs inside Snowflake. Don't pull rows into Python to clean them.

Before writing any of this, look at the raw data in Snowsight: it is NOT clean. Find the problems,
decide how to handle each one, and write your decision in a comment next to the SQL that handles it.
"""

from snowflake.connector import SnowflakeConnection

from sf_conn import get_connection, name

RAW_ORDERS = name("RAW", "ORDERS")                          # what load.py fills
ORDERS = name("CURATED", "ORDERS")                          # SHOP_DB.CURATED.<YOU>_ORDERS
ORDER_ITEMS = name("CURATED", "ORDER_ITEMS")
MONTHLY_REVENUE = name("CURATED", "MONTHLY_REVENUE")
REVENUE_BY_CATEGORY = name("CURATED", "REVENUE_BY_CATEGORY")

_LATEST_BATCH_CTE = f"""
WITH latest_batch AS (
    SELECT MAX(_batch_id) AS batch_id
    FROM {RAW_ORDERS}
),
raw_latest AS(
    SELECT
        r.record, 
        r._batch_id,
        r._loaded_at
    FROM {RAW_ORDERS} r
    JOIN latest_batch b
        ON r._batch_id = b.batch_id
)
"""

def build_orders(conn: SnowflakeConnection) -> None:
    """ORDERS: one row per order_id, with proper column types (not VARIANT). No line items here."""
    # TODO
    sql = f"""
    CREATE OR REPLACE TABLE {ORDERS} AS
    {_LATEST_BATCH_CTE},
    deduped_order AS(
        SELECT
            TRIM(record:order_id::STRING) AS order_id,
            LOWER(TRIM(record:status::STRING)) AS status,
            TRY_TO_TIMESTAMP_TZ(record:order_ts::STRING) AS order_ts,
            TRY_TO_TIMESTAMP_TZ(record:created_at::STRING) AS created_at,
            TRY_TO_TIMESTAMP_TZ(record:updated_at::STRING) AS updated_at,
            TRIM(record:customer_id::STRING) AS customer_id,
            TRIM(record:customer_name::STRING) AS customer_name,
            LOWER(TRIM(record:customer_email::STRING)) AS customer_email,
            TRIM(record:customer_country::STRING) AS customer_country,
            _batch_id
        FROM raw_latest
        WHERE record:order_id::STRING IS NOT NULL 
            AND TRIM(record:order_id::STRING) <> '' ---filter missing order_id---
        QUALIFY ROW_NUMBER() OVER(
            PARTITION BY TRIM(record:order_id::STRING)
            ORDER BY TRY_TO_TIMESTAMP_TZ(record:updated_at::STRING) DESC NULLS LAST,
                    TRY_TO_TIMESTAMP_TZ(record:order_ts::STRING) DESC NULLS LAST
        ) = 1 ---deduplicate based on updated_at and order_ts---
    )
    SELECT
        order_id, 
        status, 
        order_ts, 
        created_at, 
        updated_at,
        customer_id, 
        customer_name, 
        customer_email, 
        customer_country,
        _batch_id
    FROM deduped_order;
    """
    with conn.cursor() as cur:
        cur.execute(sql)


def build_order_items(conn: SnowflakeConnection) -> None:
    """ORDER_ITEMS: one row per line item (line_id), with its order_id and proper column types.

    The items are nested inside each order in RAW; LATERAL FLATTEN turns them into rows.
    """
    # TODO
    sql = f"""
    CREATE OR REPLACE TABLE {ORDER_ITEMS} AS
    {_LATEST_BATCH_CTE},
    flattened_items AS (
        SELECT
            TRIM(r.record:order_id::STRING) AS order_id,
            TRIM(f.value:line_id::STRING) AS line_id,
            TRY_TO_NUMBER(f.value:line_number::STRING) AS line_number,
            TRIM(f.value:product_id::STRING) AS product_id,
            TRIM(f.value:product_name::STRING) AS product_name,
            TRIM(f.value:category::STRING) AS category,
            TRY_TO_DECIMAL(f.value:quantity::STRING, 18, 4) AS quantity,
            TRY_TO_DECIMAL(f.value:unit_price::STRING, 18, 4) AS unit_price,
            TRY_TO_TIMESTAMP_TZ(r.record:updated_at::STRING) AS order_updated_at,
            r._batch_id
        FROM raw_latest r, 
        LATERAL FLATTEN(input => r.record:items) f
        WHERE r.record:order_id::STRING IS NOT NULL
            AND TRIM(r.record:order_id::STRING) <> '' -- filter missing order_id
            AND f.value:line_id::STRING IS NOT NULL
            AND TRIM(f.value:line_id::STRING) <> '' -- filter missing line_id
            AND TRY_TO_DECIMAL(f.value:quantity::STRING, 18, 4) > 0 -- filter quantity > 0
            AND TRY_TO_DECIMAL(f.value:unit_price::STRING, 18, 4) >= 0 ---filter non-numeric unit_price
    )
    SELECT
        order_id,
        line_id, 
        line_number,
        product_id,
        product_name,
        category,
        quantity,
        unit_price,
        order_updated_at,
        _batch_id
    FROM flattened_items
    QUALIFY ROW_NUMBER() OVER(
        PARTITION BY line_id
        ORDER BY order_updated_at DESC NULLS LAST) = 1; ---deduplicate based on line_id---
    """
    with conn.cursor() as cur:
        cur.execute(sql)


def build_monthly_revenue(conn: SnowflakeConnection) -> None:
    """MONTHLY_REVENUE: one row per month, with that month's revenue.

    Revenue = quantity x unit_price, counting only completed orders. Built from ORDERS and ORDER_ITEMS.
    """
    # TODO
    sql = f"""
    CREATE OR REPLACE TABLE {MONTHLY_REVENUE} AS
    SELECT
        DATE_TRUNC('MONTH', o.order_ts)::DATE AS month_start,
        SUM(i.quantity * i.unit_price)::DECIMAL(18, 2) AS revenue
    FROM {ORDERS} o
    JOIN {ORDER_ITEMS} i
        ON o.order_id = i.order_id
    WHERE o.status = 'completed' ---only count status is completed---
        AND o.order_ts IS NOT NULL 
    GROUP BY 1
    ORDER BY 1;
    """
    with conn.cursor() as cur:
        cur.execute(sql)


def build_revenue_by_category(conn: SnowflakeConnection) -> None:
    """REVENUE_BY_CATEGORY: one row per product category, with its revenue (same revenue rule as above)."""
    # TODO
    sql = f"""
    CREATE OR REPLACE TABLE {REVENUE_BY_CATEGORY} AS
    SELECT
        COALESCE(NULLIF(i.category, ''), 'Uncategorized') AS category,
        SUM(i.quantity * i.unit_price)::DECIMAL(18, 2) AS revenue
    FROM {ORDERS} o
    JOIN {ORDER_ITEMS} i
        ON o.order_id = i.order_id
    WHERE o.status = 'completed' ---only count status is completed---
        AND o.order_ts IS NOT NULL
    GROUP BY 1
    ORDER BY revenue DESC;
    """
    with conn.cursor() as cur:
        cur.execute(sql)


# In order: the revenue tables are built from ORDERS and ORDER_ITEMS
STEPS = [build_orders, build_order_items, build_monthly_revenue, build_revenue_by_category]

if __name__ == "__main__":
    with get_connection() as conn:
        for step in STEPS:
            step(conn)
            print(f"{step.__name__}: done")
