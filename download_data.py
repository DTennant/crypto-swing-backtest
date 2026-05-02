#!/usr/bin/env python3
"""Download historical crypto OHLCV data from Yahoo Finance and save as CSV."""

import json
import csv
import os
import urllib.request
from datetime import datetime, timedelta

COINS = {
    "BTC-USD": "Bitcoin",
    "ETH-USD": "Ethereum",
    "SOL-USD": "Solana",
    "XRP-USD": "XRP",
    "DOGE-USD": "Dogecoin",
}

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
YEARS = 5


def fetch_ohlcv(symbol: str, years: int = YEARS) -> list[dict]:
    """Fetch daily OHLCV from Yahoo Finance."""
    end = int(datetime.now().timestamp())
    start = int((datetime.now() - timedelta(days=years * 365)).timestamp())
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
        f"?period1={start}&period2={end}&interval=1d"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    resp = urllib.request.urlopen(req, timeout=15)
    data = json.loads(resp.read())
    result = data["chart"]["result"][0]

    timestamps = result["timestamp"]
    q = result["indicators"]["quote"][0]
    rows = []
    for i, t in enumerate(timestamps):
        o, h, l, c, v = q["open"][i], q["high"][i], q["low"][i], q["close"][i], (q.get("volume") or [None] * len(timestamps))[i]
        if None in (o, h, l, c):
            continue
        rows.append({
            "date": datetime.utcfromtimestamp(t).strftime("%Y-%m-%d"),
            "open": round(o, 6),
            "high": round(h, 6),
            "low": round(l, 6),
            "close": round(c, 6),
            "volume": int(v) if v else 0,
        })
    return rows


def save_csv(rows: list[dict], path: str):
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["date", "open", "high", "low", "close", "volume"])
        writer.writeheader()
        writer.writerows(rows)


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    for symbol, name in COINS.items():
        print(f"Fetching {name} ({symbol})...", end=" ")
        rows = fetch_ohlcv(symbol, YEARS)
        fname = symbol.replace("-", "_").lower() + ".csv"
        path = os.path.join(DATA_DIR, fname)
        save_csv(rows, path)
        print(f"{len(rows)} days → {path}")
    print("Done.")


if __name__ == "__main__":
    main()
