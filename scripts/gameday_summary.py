"""Summarize client observations and Prometheus outputs from a GameDay run."""

import json
from pathlib import Path
from statistics import quantiles
import sys


def samples(path):
    for line in path.read_text().splitlines():
        try:
            message = json.loads(json.loads(line)["msg"])
        except (ValueError, TypeError, KeyError):
            continue
        if isinstance(message, dict) and "outcome" in message and "at_ms" in message:
            yield message


def prom(path):
    return json.loads(path.read_text())["data"]["result"]


def report(path):
    observations = sorted(samples(path / "k6.log"), key=lambda sample: sample["at_ms"])
    failures = [sample for sample in observations if sample["outcome"] == "error"]
    alerts = prom(path / "ALERTS.json")
    firing_times = [
        series["values"][0][0]
        for series in alerts
        if series["metric"]["alertname"] == "FastBurn1h"
    ]
    injected = path / "injected-ms"
    activation = int(injected.read_text()) if injected.exists() else None
    first_error = failures[0]["at_ms"] if failures else None
    last_error = failures[-1]["at_ms"] if failures else None
    recovered = next((
        sample["at_ms"] for sample in observations
        if last_error is not None and sample["at_ms"] > last_error and sample["outcome"] == "success"
    ), None)
    metrics = prom(path / "gameday_cardinality_probe.json")
    keys = {"request_id", "user_id", "order_id", "url"}
    return {
        "requests": len(observations),
        "errors": len(failures),
        "test_availability_percent": round(100 * (1 - len(failures) / len(observations)), 3),
        "test_error_budget_used_percent": round(100 * len(failures) / (len(observations) * 0.005), 1),
        "p95_ms": round(quantiles([x["duration_ms"] for x in observations], n=100)[94], 3),
        "fast_burn_1h_seconds": round(min(firing_times) - activation / 1000, 3)
        if activation and firing_times else None,
        "recovery_after_first_error_seconds": round((recovered - first_error) / 1000, 3)
        if recovered is not None and first_error is not None else None,
        "native_histogram_series": len(prom(path / "gameday_http_req_duration_milliseconds.json")),
        "linear_bucket_series": len(prom(path / "gameday_http_req_duration_milliseconds_bucket.json")),
        "cardinality_probe_series": len(metrics),
        "has_disallowed_labels": any(keys.intersection(x["metric"]) for x in metrics),
    }


if __name__ == "__main__":
    print(json.dumps({path: report(Path(path)) for path in sys.argv[1:]}, indent=2))
