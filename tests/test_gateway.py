from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from psycopg import OperationalError

from kubefinops.app import create_app
from kubefinops.domain import Result, Usage
from kubefinops.provider import Simulated
from kubefinops.store import Store


def test_end_to_end(settings, store):
    event = uuid4()
    with TestClient(create_app(settings)) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        assert client.get("/readyz").status_code == 200
        response = client.post("/v1/infer", json={"prompt": "hello"},
                               headers={"Idempotency-Key": str(event)})
        assert response.json() == {
            "id": str(event), "text": "hello", "model": "sim-light",
            "usage": {"input": 5, "cached": 0, "output": 1}, "cost_micros": 4,
        }
        assert client.post("/v1/infer", json={"prompt": "b" * 1024,
                                             "complexity": "complex"}).json()["model"] == "sim-full"
        assert client.post("/v1/infer", json={"prompt": "again"},
                           headers={"Idempotency-Key": str(event)}).status_code == 409
        assert client.post("/v1/infer", json={"prompt": ""}).status_code == 422
        assert client.post("/v1/infer", json={"prompt": "😀" * 2000}).status_code == 422
        assert client.post("/v1/infer", json={
            "prompt": "[simulated provider failure]"
        }).status_code == 502
        now = datetime.now(UTC)
        interval = {"start": (now - timedelta(hours=2)).isoformat(), "end": now.isoformat()}
        store.replace_allocations(now - timedelta(hours=1), now, "test", [
            ("finops", "gateway", "gateway-123", "platform", "gateway", "local", "inference", 700),
        ])
        report = client.get("/v1/costs", params=interval).json()["platform"]
        assert report["requests"] == 3 and report["successes"] == 2
        assert report["infra_micros"] == 700 and report["cache_hit_rate"] == 0.5
        export = client.get("/v1/focus.csv", params=interval)
        assert export.status_code == 200
        assert all(value in export.text for value in ("uncertain", "opencost-allocation", str(event)))
        for route in ("/v1/costs", "/v1/focus.csv"):
            assert client.get(route, params={"start": now, "end": now}).status_code == 422
        metrics = client.get("/metrics").text
        assert 'gateway_http_requests_total{outcome="error"} 1.0' in metrics
        assert 'finops_cache_hit_rate{team="platform"} 0.5' in metrics


def test_budget_concurrency_and_restart(settings, store):
    maximum = settings.rates[settings.light_model].reserve()
    identity = settings.identity

    def reserve(_):
        return store.reserve(uuid4(), identity, settings.light_model, "openai", maximum, maximum)

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sorted(pool.map(reserve, range(8))) == ["budget"] * 7 + ["reserved"]

    real = replace(settings, api_key="fixture", budget_micros=maximum)
    with TestClient(create_app(real, Simulated())) as client:
        assert client.post("/v1/infer", json={"prompt": "again"}).status_code == 429

    with store.pool.connection() as conn:
        conn.execute("TRUNCATE inference_usage")
    with TestClient(create_app(real, Simulated())) as client:
        assert client.post("/v1/infer", json={"prompt": "first"}).status_code == 200
        assert client.post("/v1/infer", json={"prompt": "second"}).status_code == 429


def test_bad_upstream_and_storage(settings, store, monkeypatch):
    class ForeignModel:
        def infer(self, request, model):
            return Result("answer", "unexpected-model", Usage(input=1, cached=0, output=1))

    def offline(self):
        raise OperationalError("unavailable")

    monkeypatch.setattr(Store, "ready", offline)
    with TestClient(create_app(settings, ForeignModel())) as client:
        assert client.get("/readyz").status_code == 503
        assert client.post("/v1/infer", json={"prompt": "hello"}).status_code == 502
