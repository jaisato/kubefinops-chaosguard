import argparse
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sys


TAGS = ("team", "service", "env", "ai_workload_type")


def cost(path, catalog):
    total = Decimal(0)
    for item in json.loads(Path(path).read_text())["resources"]:
        if any(not isinstance(item.get(key), str) or not item[key].strip() for key in TAGS):
            raise ValueError(f"Resources require {', '.join(TAGS)}")
        quantity = item["quantity"]
        if type(quantity) is not int or quantity <= 0:
            raise ValueError("Resource quantity must be a positive integer")
        price = Decimal(catalog["prices"][item["sku"]])
        if not price.is_finite() or price < 0:
            raise ValueError("Catalog prices must be finite and nonnegative")
        total += price * quantity
    return total


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("base")
    parser.add_argument("proposal")
    parser.add_argument("--catalog", default="infra/cost/catalog.json")
    args = parser.parse_args()
    try:
        catalog = json.loads(Path(args.catalog).read_text())
        if catalog["currency"] != "EUR":
            raise ValueError("The infrastructure budget is denominated in EUR")
        base, proposed = cost(args.base, catalog), cost(args.proposal, catalog)
        delta = proposed - base
        print(f"Hetzner incremental monthly cost (EUR)\n\nBase: {base:.2f}  \n"
              f"Proposed: {proposed:.2f}  \nDelta: {delta:+.2f}  ")
        if proposed > 0:
            raise ValueError("The VPS budget allows zero additional recurring cost")
    except (KeyError, TypeError, ValueError, InvalidOperation, OSError) as error:
        print(f"\nBlocked: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
