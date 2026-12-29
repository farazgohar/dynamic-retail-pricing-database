"""
Automatic flash deal switcher for GoharMart.pk.

Every minute it calls refresh_flash_prices() in PostgreSQL:
  * a deal that starts now gets its discount applied,
  * a deal that has ended gets the normal price back,
  * the next queued deal takes over automatically.

Run from the project folder, in its own Command Prompt window, and keep it open:
    python jobs\\refresh_deals.py
Add "--once" to run a single check and stop.
"""
import os
import sys
import time
from datetime import datetime

import psycopg
from dotenv import load_dotenv

load_dotenv()
INTERVAL_SECONDS = 60


def connect():
    return psycopg.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "retail_pricing"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        autocommit=True,
    )


def run_once():
    with connect() as conn:
        conn.execute("CALL refresh_flash_prices()")
        live = conn.execute(
            "SELECT COUNT(*) FROM flash_sales WHERE LOCALTIMESTAMP BETWEEN start_time AND end_time"
        ).fetchone()[0]
    print(f"{datetime.now():%d %b %Y %H:%M:%S}  checked. Live deals now: {live}")


def main():
    once = "--once" in sys.argv
    print("GoharMart deal switcher started. Keep this window open. Press Ctrl+C to stop.")
    while True:
        try:
            run_once()
        except Exception as e:  # keep running even if the database is briefly unavailable
            print("Error:", e)
        if once:
            break
        time.sleep(INTERVAL_SECONDS)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped.")
