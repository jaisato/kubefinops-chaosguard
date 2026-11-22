import csv
import io
import json
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal


def opencost_rows(data):
    rows = []
    for allocations in data:
        for key, allocation in allocations.items():
            properties = allocation.get("properties") or {}
            if not properties.get("namespace") or key.startswith("__"):
                continue
            labels = properties.get("labels") or {}
            cost = Decimal(str(allocation["totalCost"]))
            if cost < 0 or not cost.is_finite():
                raise ValueError("invalid allocation cost")
            rows.append((
                properties["namespace"], properties.get("controller") or "unassigned",
                properties.get("pod") or "unassigned", labels.get("team", "unallocated"),
                labels.get("service", "unallocated"), labels.get("env", "unallocated"),
                labels.get("ai_workload_type", "unallocated"), int(cost * 1_000_000),
            ))
    return rows


def summarize(usage, allocations):
    def empty():
        return dict(requests=0, successes=0, cached_tokens=0, input_tokens=0,
                    output_tokens=0, cache_hits=0, ai_micros=0, infra_micros=0)

    teams = defaultdict(empty)
    for event in usage:
        total = teams[event["team"]]
        total["requests"] += 1
        total["successes"] += event["status"] == "succeeded"
        total["cache_hits"] += event["cached_tokens"] > 0
        for key in ("cached_tokens", "input_tokens", "output_tokens"):
            total[key] += event[key]
        total["ai_micros"] += event["cost_micros"]
    for row in allocations:
        teams[row["team"]]["infra_micros"] += row["cost_micros"]
    for total in teams.values():
        cost = (total["ai_micros"] + total["infra_micros"]) / 1_000_000
        total["eur_per_inference"] = cost / total["requests"] if total["requests"] else None
        total["eur_per_success"] = cost / total["successes"] if total["successes"] else None
        total["cache_hit_rate"] = (
            total["cache_hits"] / total["successes"] if total["successes"] else None
        )
    return dict(teams)


FIELDS = (
    "ChargePeriodStart", "ChargePeriodEnd", "BillingCurrency", "ChargeCategory",
    "ServiceName", "ResourceId", "BilledCost", "EffectiveCost", "Tags",
    "x_FocusProfile", "x_CostSource", "x_Model", "x_InputTokens", "x_CachedInputTokens",
    "x_UncachedInputTokens", "x_OutputTokens", "x_InferenceStatus",
)


def export_csv(usage, allocations):
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=FIELDS)
    writer.writeheader()
    for row in [*usage, *allocations]:
        inference = "created_at" in row
        start = row["created_at"] if inference else row["period_start"]
        end = start + timedelta(microseconds=1) if inference else row["period_end"]
        cost = Decimal(row["cost_micros"]) / 1_000_000
        writer.writerow({
            "ChargePeriodStart": start.isoformat(),
            "ChargePeriodEnd": end.isoformat(),
            "BillingCurrency": "EUR",
            "ChargeCategory": "Usage",
            "ServiceName": row["service"],
            "ResourceId": str(row["id"]) if inference else (
                f'{row["cluster"]}/{row["namespace"]}/{row["deployment"]}/{row["pod"]}'
            ),
            "EffectiveCost": format(cost, "f") if not inference or row["status"] == "succeeded"
            else "",
            "Tags": json.dumps({
                "team": row["team"], "service": row["service"], "env": row["env"],
                "ai_workload_type": row["workload"],
            }),
            "x_FocusProfile": "1.4-derived+1.5rc-ai",
            "x_CostSource": row["source"] if inference else "opencost-allocation",
            "x_Model": row.get("model", ""),
            "x_InputTokens": row.get("input_tokens", ""),
            "x_CachedInputTokens": row.get("cached_tokens", ""),
            "x_UncachedInputTokens": row["input_tokens"] - row["cached_tokens"] if inference else "",
            "x_OutputTokens": row.get("output_tokens", ""),
            "x_InferenceStatus": row.get("status", ""),
        })
    return output.getvalue()


def check_window(start: datetime, end: datetime) -> bool:
    return (
        start.utcoffset() is not None and end.utcoffset() is not None
        and 0 < (end - start).total_seconds() <= 31 * 86400
    )
