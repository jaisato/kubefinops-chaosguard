from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
import logging
from time import monotonic
from uuid import UUID, uuid4

from fastapi import FastAPI, Header, HTTPException, Response
from httpx import HTTPError
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest
from prometheus_client.core import GaugeMetricFamily
from psycopg import Error
from psycopg_pool import PoolTimeout

from .domain import Inference, MAX_INPUT_TOKENS, MAX_OUTPUT_TOKENS
from .provider import OpenAI, Provider, Simulated
from .report import check_window, export_csv, summarize
from .settings import Settings
from .store import Store


log = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, provider: Provider | None = None):
    settings = settings or Settings.from_env()
    store = Store(settings.dsn)
    provider = provider or (OpenAI(settings.api_key) if settings.api_key else Simulated())
    source = "openai" if settings.api_key else "simulated"

    registry = CollectorRegistry()
    requests = Counter("gateway_http_requests", "Inference responses", ["outcome"], registry=registry)
    requests.labels("success")
    requests.labels("error")
    latency = Histogram("gateway_inference_seconds", "Inference latency", registry=registry)
    tokens = Counter("gateway_tokens", "Measured inference tokens", ["kind"], registry=registry)
    for kind in ("input", "cached", "output"):
        tokens.labels(kind)

    telemetry = None
    log_provider = None
    log_handler = None
    if settings.otlp_endpoint:
        resource = Resource.create({
            "service.name": settings.identity.service,
            "deployment.environment.name": settings.identity.env,
        })
        telemetry = TracerProvider(resource=resource)
        telemetry.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(
            endpoint=settings.otlp_endpoint.rstrip("/") + "/v1/traces"
        )))

        log_provider = LoggerProvider(resource=resource)
        log_provider.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter(
            endpoint=settings.otlp_endpoint.rstrip("/") + "/v1/logs"
        )))
        log_handler = LoggingHandler(level=logging.INFO, logger_provider=log_provider)

    @asynccontextmanager
    async def lifecycle(application):
        try:
            store.open()
            if log_handler:
                log.addHandler(log_handler)
                log.setLevel(logging.INFO)
            yield
        finally:
            store.close()
            if telemetry:
                telemetry.shutdown()
            if log_handler and log_provider:
                log.removeHandler(log_handler)
                log_provider.shutdown()

    app = FastAPI(lifespan=lifecycle)
    if telemetry:
        FastAPIInstrumentor.instrument_app(
            app, tracer_provider=telemetry, excluded_urls="healthz,readyz,metrics"
        )

    @app.middleware("http")
    async def observe(request, call_next):
        if request.url.path != "/v1/infer" or request.method != "POST":
            return await call_next(request)
        started = monotonic()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            if status < 400 or status >= 500:
                requests.labels("error" if status >= 500 else "success").inc()
                latency.observe(monotonic() - started)

    @app.get("/healthz")
    def health():
        return {"status": "ok"}

    @app.get("/readyz")
    def readiness():
        try:
            store.ready()
        except (Error, PoolTimeout) as exc:
            raise HTTPException(503, "storage unavailable") from exc
        return {"status": "ready"}

    @app.get("/metrics")
    def metrics():
        scrape = CollectorRegistry()
        scrape.register(requests)
        scrape.register(latency)
        scrape.register(tokens)

        class Economics:
            def collect(self):
                end = datetime.now(UTC)
                start = end - timedelta(days=1)
                totals = summarize(store.usage(start, end), store.allocations(start, end))
                for metric in ("eur_per_inference", "eur_per_success", "cache_hit_rate"):
                    sample = GaugeMetricFamily(f"finops_{metric}", metric, labels=["team"])
                    for team, total in totals.items():
                        if total[metric] is not None:
                            sample.add_metric([team], total[metric])
                    yield sample

        scrape.register(Economics())
        return Response(generate_latest(scrape), media_type="text/plain; version=0.0.4")

    @app.post("/v1/infer")
    def infer(request: Inference, idempotency_key: UUID | None = Header(default=None)):
        event_id = idempotency_key or uuid4()
        model = settings.light_model if request.complexity == "simple" else settings.full_model
        price = settings.rates[model]
        reserve = price.reserve()
        status = store.reserve(event_id, settings.identity, model, source, reserve,
                               settings.budget_micros)
        if status == "duplicate":
            raise HTTPException(409, "inference already attempted")
        if status == "budget":
            raise HTTPException(429, "inference budget exhausted")
        try:
            result = provider.infer(request, model)
            if (
                not (result.model == model or result.model.startswith(model + "-"))
                or result.usage.input > MAX_INPUT_TOKENS
                or result.usage.output > MAX_OUTPUT_TOKENS
            ):
                raise ValueError("inference exceeded its reservation envelope")
            cost = price.cost(result.usage)
        except (HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
            store.mark_uncertain(event_id)
            log.warning("Inference failed for %s via %s", model, type(exc).__name__)
            raise HTTPException(502, "inference failed") from exc
        store.settle(event_id, result, cost)
        tokens.labels("input").inc(result.usage.input)
        tokens.labels("cached").inc(result.usage.cached)
        tokens.labels("output").inc(result.usage.output)
        log.info("Inference completed: model=%s input_tokens=%d", result.model, result.usage.input)
        return {
            "id": event_id, "text": result.text, "model": result.model,
            "usage": result.usage, "cost_micros": cost,
        }

    @app.get("/v1/costs")
    def costs(start: datetime, end: datetime):
        if not check_window(start, end):
            raise HTTPException(422, "require timezone and a positive window up to 31 days")
        return summarize(store.usage(start, end), store.allocations(start, end))

    @app.get("/v1/focus.csv")
    def focus(start: datetime, end: datetime):
        if not check_window(start, end):
            raise HTTPException(422, "require timezone and a positive window up to 31 days")
        return Response(export_csv(store.usage(start, end), store.allocations(start, end)),
                        media_type="text/csv")

    return app
