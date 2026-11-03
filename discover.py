"""Read-only market discovery. Use a SERIES_TICKER to scope to election contracts."""
import argparse
import requests
from rich.console import Console
from rich.table import Table

BASE = "https://external-api.kalshi.com/trade-api/v2"


def fetch_market_snapshot(series: str, limit: int = 100) -> dict:
    """Public GET only; disable netrc/environment credentials and retain original bytes."""
    from datetime import datetime, timezone
    from hashlib import sha256
    if not series.isalnum() or not 1 <= limit <= 1000:
        raise ValueError("Invalid public discovery query")
    with requests.Session() as session:
        session.trust_env = False
        response = session.get(f"{BASE}/markets", params={"limit": limit, "status": "open",
            "series_ticker": series}, timeout=15, allow_redirects=False)
        raw = response.content
        received = datetime.now(timezone.utc)
    response.raise_for_status()
    if response.status_code != 200:
        raise ValueError("Unexpected discovery response")
    data = response.json()
    if data.get("cursor"):
        raise ValueError("Incomplete discovery page; narrow series or increase limit")
    return dict(url=response.url, received_at=received.isoformat(), headers=dict(response.headers),
                sha256=sha256(raw).hexdigest(), raw=raw, markets=data.get("markets", []))


def fetch_markets(series: str | None, limit: int = 20) -> list[dict]:
    if series:
        return fetch_market_snapshot(series, limit)["markets"]
    with requests.Session() as session:
        session.trust_env = False
        response = session.get(f"{BASE}/markets", params={"limit": limit, "status": "open"}, timeout=15)
        response.raise_for_status()
        return response.json().get("markets", [])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--series", help="Series ticker for the election family")
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()
    markets = fetch_markets(args.series, args.limit)
    table = Table(title="Kalshi open contracts (read-only)")
    for col in ("Ticker", "Title", "YES bid", "YES ask", "Volume"):
        table.add_column(col)
    for m in markets:
        table.add_row(m.get("ticker", ""), (m.get("title") or "")[:65],
                      str(m.get("yes_bid_dollars", "?")),
                      str(m.get("yes_ask_dollars", "?")),
                      str(m.get("volume_fp", "?")))
    Console().print(table)
    Console().print("Select a ticker and run: python monitor.py YOUR_TICKER")
    if not args.series:
        Console().print("[yellow]These are all open categories, not election-filtered. Pass --series to scope discovery.[/yellow]")

if __name__ == "__main__":
    main()
