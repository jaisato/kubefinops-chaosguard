import json
from pathlib import Path


def main():
    totals = json.loads(Path("artifacts/coverage.json").read_text())["totals"]
    metrics = {
        "lines": (totals["covered_lines"], totals["num_statements"]),
        "branches": (totals["covered_branches"], totals["num_branches"]),
    }
    failed = False
    for name, (covered, total) in metrics.items():
        percent = 100 * covered / total
        print(f"{name}: {percent:.2f}% ({covered}/{total})")
        failed |= percent < 90
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
