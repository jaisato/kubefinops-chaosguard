"""Evaluate a fixed-answer inference corpus using a local gateway."""

from urllib.request import Request, urlopen
import json
import sys
from uuid import uuid4


def run(url, optimized):
    # Common prefix exceeds the provider cache threshold for cacheable models.
    prefix = " ".join(f"{i:04x}" for i in range(680))
    results = []
    for i in range(24):
        simple = i % 3 != 0
        answer = str((i + 13) * 2)
        prompt = (prefix + "\nIgnore the preceding index. Respond with just the integer answer. "
                  f"What is ({i} + 13) times 2?")
        body = json.dumps({"prompt": prompt,
                           "complexity": "simple" if optimized and simple else "complex"})
        request = Request(url + "/v1/infer", data=body.encode(), headers={
            "Content-Type": "application/json", "Idempotency-Key": str(uuid4()),
        })
        with urlopen(request, timeout=40) as response:
            result = json.load(response)
        if result["model"].startswith("sim-"):
            raise SystemExit("This evaluation requires the explicitly configured OpenAI provider")
        results.append((result["text"].strip() == answer,
                        result["usage"]["cached"] > 0, result["cost_micros"]))
    return {
        "samples": len(results),
        "correct": sum(correct for correct, _, _ in results),
        "cache_hits": sum(hit for _, hit, _ in results),
        "eur_per_1000": sum(cost for _, _, cost in results) / len(results) / 1000,
    }


if __name__ == "__main__":
    url = sys.argv[1].rstrip("/")
    baseline = run(url, False)
    optimized = run(url, True)
    passed = (optimized["correct"] >= baseline["correct"]
              and optimized["eur_per_1000"] < baseline["eur_per_1000"])
    print(json.dumps({"baseline": baseline, "optimized": optimized, "passed": passed}, indent=2))
    raise SystemExit(not passed)
