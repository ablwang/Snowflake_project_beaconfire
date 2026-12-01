"""Snowflake connection. Run this first to check that you can log in:

    python sf_conn.py

load.py and transform.py import get_connection() and name() from here.
"""

import os
from pathlib import Path

import snowflake.connector
from dotenv import load_dotenv

load_dotenv()


def get_connection() -> snowflake.connector.SnowflakeConnection:
    """Log in with your private key file (no password). Every value comes from .env.

    No default schema is set: always write full names (SHOP_DB.RAW.xxx), or use name() below.
    """
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        authenticator="SNOWFLAKE_JWT",
        private_key_file=str(Path(os.environ["SNOWFLAKE_PRIVATE_KEY_PATH"]).expanduser()),
        role=os.environ["SNOWFLAKE_ROLE"],
        warehouse=os.environ["SNOWFLAKE_WAREHOUSE"],
        database=os.environ["SNOWFLAKE_DATABASE"],
    )


def name(schema: str, obj: str) -> str:
    """Full name of one of YOUR objects: name("RAW", "ORDERS") -> SHOP_DB.RAW.WANG_ETHAN_ORDERS.

    Everyone works in the same two schemas, so build every table, stage and file format name with this.
    """
    db, user = os.environ["SNOWFLAKE_DATABASE"].upper(), os.environ["SNOWFLAKE_USER"].upper()
    return f"{db}.{schema.upper()}.{user}_{obj.upper()}"


if __name__ == "__main__":
    with get_connection() as conn:
        user, role, warehouse = conn.cursor().execute(
            "SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE()"
        ).fetchone()
    print(f"Connected OK as {user} (role {role}, warehouse {warehouse})")
    print(f"Your RAW table will be {name('RAW', 'ORDERS')}")
