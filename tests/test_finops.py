from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest

from kubefinops.collect import collect, main
from kubefinops.domain import Inference, Usage
from kubefinops.provider import OpenAI
from kubefinops.report import check_window, opencost_rows, summarize
from kubefinops.settings import Settings


def test_real_provider_parsing(monkeypatch):
    payload = {
        "model": "gpt-4.1-mini-2025-04-14",
        "choices": [{"message": {"content": "ok"}}],
        "usage": {"prompt_tokens": 1100, "prompt_tokens_details": {"cached_tokens": 1024},
                  "completion_tokens": 5},
    }

    def post(url, **options):
        assert options["json"]["max_completion_tokens"] == 128
        assert options["headers"]["Authorization"] == "Bearer test-key"
        return httpx.Response(200, json=payload, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    provider = OpenAI("test-key")
    result = provider.infer(Inference(prompt="text"), "gpt-4.1-mini")
    assert result.usage.cached == 1024 and result.text == "ok"
    del payload["usage"]["prompt_tokens_details"]
    assert provider.infer(Inference(prompt="text"), "gpt-4.1-mini").usage.cached == 0
    payload["choices"][0]["message"]["content"] = ""
    with pytest.raises(ValueError):
        provider.infer(Inference(prompt="text"), "gpt-4.1-mini")
    with pytest.raises(ValueError):
        Usage(input=1, cached=2, output=0)


def test_exchange_attribution_reimport_and_cli(store, settings, monkeypatch):
    allocation = {"properties": {"namespace": "finops", "controller": "gateway", "pod": "pod",
                  "labels": {"team": "platform", "service": "gateway", "env": "local",
                             "ai_workload_type": "inference"}}, "totalCost": 0.005}
    dataset = [{"__idle__": {"properties": None}, "gateway": allocation}]

    def get(url, **kwargs):
        assert url.endswith("/allocation/compute")
        assert kwargs["params"]["aggregate"] == "namespace,controller,pod"
        start, end = (int(value) for value in kwargs["params"]["window"].split(","))
        assert end - start == 3600 and end % 3600 == 0
        assert kwargs["params"]["includeAggregatedMetadata"] == "true"
        return httpx.Response(200, json={"data": dataset}, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", get)
    now = datetime.now(UTC)
    assert collect(store, "http://opencost/", "kind", now, Decimal("0.9")) == 1
    assert collect(store, "http://opencost/", "kind", now, Decimal("0.9")) == 1
    rows = store.allocations(now - timedelta(hours=2), now)
    assert len(rows) == 1 and rows[0]["cost_micros"] == 4500
    assert summarize([], rows)["platform"]["eur_per_success"] is None
    allocation["properties"] = {"namespace": "finops"}
    assert opencost_rows(dataset)[0][:4] == ("finops", "unassigned", "unassigned", "unallocated")
    for key, value in {
        "DATABASE_URL": settings.dsn, "CLUSTER": "kind", "OPENCOST_ENDPOINT": "http://opencost",
        "OPENCOST_USD_TO_EUR": "0.9",
    }.items():
        monkeypatch.setenv(key, value)
    main()
    dataset.clear()
    assert collect(store, "http://opencost", "kind", now, Decimal("0.9")) == 0
    assert store.allocations(now - timedelta(hours=2), now)
    monkeypatch.setenv("OPENCOST_USD_TO_EUR", "-1")
    with pytest.raises(ValueError):
        main()
    allocation["totalCost"] = -1
    with pytest.raises(ValueError):
        opencost_rows([{"bad": allocation}])


def test_load_explicit_rates(monkeypatch, settings):
    monkeypatch.setenv("INFERENCE_PROVIDER", "unknown")
    with pytest.raises(ValueError, match="INFERENCE_PROVIDER"):
        Settings.from_env()
    monkeypatch.setenv("INFERENCE_PROVIDER", "openai")
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        Settings.from_env()
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("MODEL_RATES_EUR", '{"gpt-4.1-mini":[0.4,0.1,1.6],"gpt-4.1":[2,0.5,8]}')
    assert Settings.from_env().rates["gpt-4.1-mini"].input == Decimal("0.4")
    monkeypatch.setenv("MODEL_RATES_EUR", '{"gpt-4.1-mini":[0.4,0.8,1.6],"gpt-4.1":[2,0.5,8]}')
    with pytest.raises(ValueError):
        Settings.from_env()
    assert not check_window(datetime(2026, 1, 1), datetime(2026, 1, 2))
