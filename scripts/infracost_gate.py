import json
from decimal import Decimal
from pathlib import Path
import sys


def main():
    report = json.loads(Path(sys.argv[1]).read_text())
    value = report.get("totalMonthlyCost")
    if value is None or not report.get("projects"):
        raise SystemExit("Infracost returned no known price")
    # Fixture conversion only. The actual Hetzner delta uses EUR invoice rates.
    eur = Decimal(value) * Decimal("0.92")
    print(f"Infracost fixture monthly estimate: EUR {eur:.2f}")
    if eur > 10:
        raise SystemExit("Infracost fixture exceeds EUR 10/month")


if __name__ == "__main__":
    main()
