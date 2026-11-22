import json
import os
from dataclasses import dataclass
from decimal import Decimal

from .domain import Identity, Price


@dataclass(frozen=True)
class Settings:
    dsn: str
    identity: Identity
    rates: dict[str, Price]
    light_model: str
    full_model: str
    budget_micros: int = 5_000_000
    api_key: str = ""
    otlp_endpoint: str = ""

    @classmethod
    def from_env(cls):
        mode = os.getenv("INFERENCE_PROVIDER", "simulated")
        if mode not in ("simulated", "openai"):
            raise ValueError("INFERENCE_PROVIDER must be simulated or openai")
        key = os.getenv("OPENAI_API_KEY", "") if mode == "openai" else ""
        if mode == "openai" and not key:
            raise ValueError("OpenAI mode requires OPENAI_API_KEY")
        light, full = ("gpt-4.1-mini", "gpt-4.1") if key else ("sim-light", "sim-full")
        if key:
            raw_rates = json.loads(os.environ["MODEL_RATES_EUR"])
            rates = {
                model: Price(*(Decimal(str(rate)) for rate in values))
                for model, values in raw_rates.items()
            }
        else:
            rates = {
                light: Price(Decimal("0.4"), Decimal("0.1"), Decimal("1.6")),
                full: Price(Decimal("2"), Decimal("0.5"), Decimal("8")),
            }
        for model in (light, full):
            price = rates[model]
            if not 0 <= price.cached <= price.input or price.input <= 0 or price.output <= 0:
                raise ValueError(f"invalid price for {model}")
        return cls(
            dsn=os.environ["DATABASE_URL"],
            identity=Identity(
                os.getenv("TEAM", "platform"),
                os.getenv("SERVICE", "gateway"),
                os.getenv("APP_ENV", "local"),
                os.getenv("AI_WORKLOAD_TYPE", "inference"),
            ),
            rates=rates,
            light_model=light,
            full_model=full,
            api_key=key,
            otlp_endpoint=os.getenv("OTLP_HTTP_ENDPOINT", ""),
        )
