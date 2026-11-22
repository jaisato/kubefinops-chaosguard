from dataclasses import astuple
from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .domain import Identity, Result


SCHEMA = """
CREATE TABLE IF NOT EXISTS inference_usage (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    team text NOT NULL, service text NOT NULL, env text NOT NULL, workload text NOT NULL,
    source text NOT NULL,
    model text NOT NULL,
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','succeeded','uncertain')),
    input_tokens integer NOT NULL DEFAULT 0, cached_tokens integer NOT NULL DEFAULT 0,
    output_tokens integer NOT NULL DEFAULT 0,
    reserved_micros bigint NOT NULL CHECK (reserved_micros >= 0),
    cost_micros bigint NOT NULL DEFAULT 0 CHECK (cost_micros >= 0)
);
CREATE INDEX IF NOT EXISTS inference_created_at ON inference_usage (created_at);
CREATE INDEX IF NOT EXISTS inference_source_status ON inference_usage (source, status);
CREATE TABLE IF NOT EXISTS allocations (
    period_start timestamptz NOT NULL, period_end timestamptz NOT NULL,
    cluster text NOT NULL, namespace text NOT NULL, deployment text NOT NULL, pod text NOT NULL,
    team text NOT NULL, service text NOT NULL, env text NOT NULL, workload text NOT NULL,
    cost_micros bigint NOT NULL CHECK (cost_micros >= 0),
    PRIMARY KEY (period_start, period_end, cluster, namespace, deployment, pod)
);
"""


class Store:
    def __init__(self, dsn: str):
        self.pool = ConnectionPool(dsn, open=False, min_size=1, max_size=8,
                                   kwargs={"row_factory": dict_row})

    def open(self):
        self.pool.open(wait=True, timeout=15)
        with self.pool.connection() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(54108250)")
            conn.execute(SCHEMA)

    def close(self):
        self.pool.close()

    def reserve(
        self,
        event_id: UUID,
        identity: Identity,
        model: str,
        source: str,
        maximum: int,
        budget: int,
    ) -> str:
        with self.pool.connection() as conn:
            # Every real reservation checks the same balance, across all API replicas.
            if source == "openai":
                conn.execute("SELECT pg_advisory_xact_lock(54108251)")
            if conn.execute("SELECT 1 FROM inference_usage WHERE id = %s", (event_id,)).fetchone():
                return "duplicate"
            if source == "openai":
                balance = conn.execute("""
                    SELECT COALESCE(SUM(CASE WHEN status = 'succeeded' THEN cost_micros
                                             ELSE reserved_micros END), 0) AS spent
                    FROM inference_usage WHERE source = 'openai'
                """).fetchone()
                if balance["spent"] + maximum > budget:
                    return "budget"
            inserted = conn.execute("""
                INSERT INTO inference_usage
                (id, team, service, env, workload, source, model, reserved_micros)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (id) DO NOTHING
                RETURNING id
            """, (event_id, *astuple(identity), source, model, maximum)).fetchone()
            return "reserved" if inserted else "duplicate"

    def settle(self, event_id: UUID, result: Result, cost: int):
        with self.pool.connection() as conn:
            conn.execute("""
                UPDATE inference_usage SET status='succeeded', model=%s, input_tokens=%s,
                  cached_tokens=%s, output_tokens=%s, cost_micros=%s
                WHERE id=%s AND status='pending'
            """, (result.model, result.usage.input, result.usage.cached, result.usage.output,
                  cost, event_id))

    def mark_uncertain(self, event_id: UUID):
        with self.pool.connection() as conn:
            conn.execute("""
                UPDATE inference_usage SET status='uncertain'
                WHERE id=%s AND status='pending'
            """, (event_id,))

    def replace_allocations(
        self, start: datetime, end: datetime, cluster: str, rows: list[tuple[Any, ...]],
    ):
        with self.pool.connection() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(54108252)")
            conn.execute("""
                DELETE FROM allocations WHERE period_start=%s AND period_end=%s AND cluster=%s
            """, (start, end, cluster))
            with conn.cursor() as cursor:
                cursor.executemany(
                    "INSERT INTO allocations VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    [(start, end, cluster, *row) for row in rows],
                )

    def usage(self, start: datetime, end: datetime):
        with self.pool.connection() as conn:
            return conn.execute("""
                SELECT * FROM inference_usage WHERE created_at >= %s AND created_at < %s
                ORDER BY created_at, id
            """, (start, end)).fetchall()

    def allocations(self, start: datetime, end: datetime):
        with self.pool.connection() as conn:
            return conn.execute("""
                SELECT * FROM allocations WHERE period_start >= %s AND period_end <= %s
                ORDER BY period_start, cluster, namespace, deployment, pod
            """, (start, end)).fetchall()

    def ready(self):
        with self.pool.connection() as conn:
            conn.execute("SELECT 1")
