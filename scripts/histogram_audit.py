"""Compare Prometheus p95 estimates with paired raw k6 observations."""

import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlencode

from gameday_summary import prom, report


def measure(directory: Path, linear: bool):
    metric = "gameday_http_req_duration_milliseconds"
    file = directory / f"{metric}{'_bucket' if linear else ''}.json"
    series = prom(file)
    if not series:
        raise ValueError(f"{directory}: no histogram samples")
    job = series[0]["metric"]["job"]
    points = (
        point
        for item in series
        for field in ("values", "histograms")
        for point in item.get(field, [])
    )
    last = max(point[0] for point in points)
    query = (
        f'histogram_quantile(0.95, sum by (le) ({metric}_bucket{{job="{job}"}}))'
        if linear
        else f'histogram_quantile(0.95, sum({metric}{{job="{job}"}}))'
    )
    path = ("/api/v1/namespaces/observability/services/http:prometheus:tcp-9090"
            "/proxy/api/v1/query?" + urlencode({"query": query, "time": last}))
    response = json.loads(subprocess.check_output(["kubectl", "get", "--raw", path]))
    estimate = float(response["data"]["result"][0]["value"][1])
    reference = report(directory)["p95_ms"]
    return {
        "reference_ms": reference,
        "estimate_ms": round(estimate, 3),
        "absolute_error_ms": round(abs(estimate - reference), 3),
        "prometheus_series": len(series),
    }


if __name__ == "__main__":
    print(json.dumps({
        "linear": measure(Path(sys.argv[1]), linear=True),
        "exponential": measure(Path(sys.argv[2]), linear=False),
    }, indent=2))
