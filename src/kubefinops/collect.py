from datetime import UTC, datetime, timedelta
from decimal import Decimal
import os

import httpx

from .report import opencost_rows
from .store import Store


def collect(store: Store, endpoint: str, cluster: str, now: datetime, usd_to_eur: Decimal):
    end = now.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(hours=1)
    return collect_window(store, endpoint, cluster, start, end, usd_to_eur)


def collect_window(store: Store, endpoint: str, cluster: str,
                   start: datetime, end: datetime, usd_to_eur: Decimal):
    response = httpx.get(endpoint.rstrip("/") + "/allocation/compute", params={
        "window": f"{int(start.timestamp())},{int(end.timestamp())}",
        "aggregate": "namespace,controller,pod",
        "includeAggregatedMetadata": "true",
    }, timeout=30)
    response.raise_for_status()
    rows = opencost_rows(response.json()["data"])
    if rows:
        converted = [(*row[:-1], int(Decimal(row[-1]) * usd_to_eur)) for row in rows]
        store.replace_allocations(start, end, cluster, converted)
    return len(rows)


def main():
    store = Store(os.environ["DATABASE_URL"])
    try:
        store.open()
        rate = Decimal(os.environ["OPENCOST_USD_TO_EUR"])
        if not rate.is_finite() or rate <= 0:
            raise ValueError("OpenCost exchange rate must be positive")
        count = collect(store, os.environ["OPENCOST_ENDPOINT"], os.environ["CLUSTER"],
                        datetime.now(UTC), rate)
        print(f"Stored {count} OpenCost allocations")
    finally:
        store.close()


if __name__ == "__main__":
    main()
