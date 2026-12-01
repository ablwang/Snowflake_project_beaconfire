"""Load: save every order to a file, then copy that file into your RAW table in Snowflake.

    python load.py

Every run is one batch: a full copy of all orders, appended to your RAW orders table with its own batch id.
RAW keeps the orders exactly as the API sent them; cleaning happens later, in transform.py.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from snowflake.connector import SnowflakeConnection

from extract import extract_orders
from sf_conn import get_connection, name

import json
import uuid
from datetime import datetime, timezone

RAW_ORDERS = name("RAW", "ORDERS")             # SHOP_DB.RAW.<YOU>_ORDERS
STAGE = name("RAW", "ORDERS_STAGE")            # SHOP_DB.RAW.<YOU>_ORDERS_STAGE
FILE_FORMAT = name("RAW", "JSONL_FORMAT")      # SHOP_DB.RAW.<YOU>_JSONL_FORMAT
OUTPUT_DIR = Path(__file__).resolve().parent / "output"


def new_batch_id() -> str:
    """Return a new, unique id for this run. Tip: start it with the current UTC time, so ids sort by time."""
    # TODO
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{ts}_{uuid.uuid4().hex[:6]}"


def extract_to_file(base_url: str, api_key: str, batch_id: str) -> Path:
    """Write every order to OUTPUT_DIR/<batch_id>.jsonl, one order per line as JSON, and return the path.

    Think about this: if the extract fails halfway, you should not be left with a half-written file
    that looks finished.
    """
    # TODO
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    final_path = OUTPUT_DIR / f"{batch_id}.jsonl"
    tmp_path = OUTPUT_DIR / f"{batch_id}.jsonl.tmp"

    try:
        with tmp_path.open("w", encoding="utf-8") as f:
            for order in extract_orders(base_url, api_key):
                f.write(json.dumps(order, ensure_ascii=False) + "\n")
        tmp_path.replace(final_path)
        return final_path
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def create_raw_objects(conn: SnowflakeConnection) -> None:
    """Create your file format, stage and RAW table if they don't exist yet (running it again changes nothing).

      FILE_FORMAT  a JSON file format: one order (one JSON object) per line
      STAGE        an internal stage that uses FILE_FORMAT; load.py uploads files here
      RAW_ORDERS   one row per order per batch, with columns:
                     record      VARIANT        the whole order, exactly as the API sent it
                     _batch_id   STRING         which run loaded it
                     _loaded_at  TIMESTAMP_TZ   when it was loaded
    """
    # TODO
    with conn.cursor() as cur:
        cur.execute(
            f"""
            CREATE FILE FORMAT IF NOT EXISTS {FILE_FORMAT}
                TYPE = JSON
            """
        )
        cur.execute(
            f"""
            CREATE STAGE IF NOT EXISTS {STAGE}
                FILE_FORMAT = (FORMAT_NAME = '{FILE_FORMAT}')
            """
        )
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {RAW_ORDERS} (
                record VARIANT,
                _batch_id STRING,
                _loaded_at TIMESTAMP_TZ
            )
            """
        )

def _count_lines(path: Path) -> int:
    with path.open("r", encoding="utf-8") as f:
        return sum(1 for _ in f)
    
def load_file(conn: SnowflakeConnection, batch_id: str, path: Path) -> int:
    """Load one batch file into RAW_ORDERS and return how many rows were loaded.

      - If this batch_id is already in the table, load nothing and return 0
        (so running it twice never loads the same batch twice).
      - Upload the file to STAGE with PUT.
      - COPY INTO RAW_ORDERS from that one file only.
        Tip: in COPY, name the file format in full: FILE_FORMAT = (FORMAT_NAME = '<full name>').
      - Check that the rows loaded match the number of lines in the file.
    """
    # TODO
    expected_rows = _count_lines(path)
    staged_file = f"{path.name}.gz"
    local_uri = path.resolve().as_uri().replace(" ", "%20")

    with conn.cursor() as cur:
        cur.execute(
            f"SELECT COUNT(*) FROM {RAW_ORDERS} WHERE _batch_id = %s",
            (batch_id,),
        )
        if cur.fetchone()[0] > 0:
            return 0

        cur.execute(f"PUT {local_uri} @{STAGE} AUTO_COMPRESS=TRUE OVERWRITE=TRUE")

        cur.execute(
            f"""
            COPY INTO {RAW_ORDERS} (record, _batch_id, _loaded_at)
            FROM (
                SELECT
                    $1, 
                    %s, 
                    CURRENT_TIMESTAMP()
                FROM @{STAGE}/{staged_file}
            )
            FILE_FORMAT = (FORMAT_NAME = '{FILE_FORMAT}')
            ON_ERROR = 'ABORT_STATEMENT'
            """,
            (batch_id,),
        )

        cur.execute(
            f"SELECT COUNT(*) FROM {RAW_ORDERS} WHERE _batch_id = %s",
            (batch_id,),
        )
        loaded_rows = cur.fetchone()[0]

    if loaded_rows != expected_rows:
        raise ValueError(
            f"Row count does not match for batch {batch_id}: loaded {loaded_rows}, expected {expected_rows}"
        )
    return loaded_rows


if __name__ == "__main__":
    load_dotenv()
    batch_id = new_batch_id()
    path = extract_to_file(os.environ["API_BASE_URL"], os.environ["API_KEY"], batch_id)
    with get_connection() as conn:
        create_raw_objects(conn)
        rows = load_file(conn, batch_id, path)
    print(f"Batch {batch_id}: loaded {rows} rows into {RAW_ORDERS}")
