"""Schema contract for synthetic crypto-finding events (Pandera + Polars).

Validation happens at the boundary: generated or ingested frames must
satisfy this contract before masking, persistence or analytics. A frame
that violates it raises ``pandera.errors.SchemaError`` — bad data fails
loudly instead of flowing into the lake.
"""
from __future__ import annotations

import polars as pl
from pandera.polars import Check, Column, DataFrameSchema

PROFILES = ("finance", "healthcare", "logistics")
SEVERITIES = ("critical", "high", "medium", "low")
ENGINES = ("Oracle", "PostgreSQL", "SQL Server", "MongoDB", "Snowflake", "Redis")
KEY_ALGORITHMS = ("RSA", "ECDSA", "ML-KEM-768", "ML-DSA-65")
TLS_VERSIONS = ("TLSv1.0", "TLSv1.1", "TLSv1.2", "TLSv1.3")
# Single source of truth: these are exactly the rule IDs defined by the
# core rules engine (qtdb/core/rules_engine.py RULES). A regression test
# asserts set(RULE_IDS) == {r.rule_id for r in RULES}; do not invent
# synthetic-only IDs here.
RULE_IDS = (
    "QTDB-TLS-001", "QTDB-ENC-002", "QTDB-NET-003",
    "QTDB-AUTH-004", "QTDB-PRIV-005",
)
# Severity is a property of the rule, never sampled independently.
RULE_SEVERITY = {
    "QTDB-TLS-001": "high",
    "QTDB-ENC-002": "high",
    "QTDB-NET-003": "critical",
    "QTDB-AUTH-004": "medium",
    "QTDB-PRIV-005": "high",
}
# Valid key sizes / parameter sets per algorithm. ML-KEM-768 and
# ML-DSA-65 carry their parameter set in the algorithm name.
KEY_SIZES_BY_ALGORITHM = {
    "RSA": (2048, 3072, 4096),
    "ECDSA": (256,),
    "ML-KEM-768": (768,),
    "ML-DSA-65": (65,),
}

EVENT_SCHEMA = DataFrameSchema(
    {
        "event_id": Column(pl.Int64, Check.ge(0), unique=True),
        "profile": Column(pl.Utf8, Check.isin(list(PROFILES))),
        "db_id": Column(pl.Utf8, Check.str_matches(r"^(FIN|HOSP|MNL)-\d{5}$")),
        "engine": Column(pl.Utf8, Check.isin(list(ENGINES))),
        "severity": Column(pl.Utf8, Check.isin(list(SEVERITIES))),
        "rule_id": Column(pl.Utf8, Check.isin(list(RULE_IDS))),
        "key_algorithm": Column(pl.Utf8, Check.isin(list(KEY_ALGORITHMS))),
        "key_size": Column(pl.Int64, Check.isin([65, 256, 768, 2048, 3072, 4096])),
        "tls_version": Column(pl.Utf8, Check.isin(list(TLS_VERSIONS))),
        "criticality": Column(pl.Int64, Check.in_range(1, 5)),
        "records_exposed": Column(pl.Int64, Check.ge(0)),
        "retention_years_x": Column(pl.Int64, Check.in_range(0, 100)),
        "migration_years_y": Column(pl.Int64, Check.in_range(0, 20)),
        "observed_day_offset": Column(pl.Int64, Check.in_range(0, 364)),
        "owner_email": Column(pl.Utf8, Check.str_matches(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")),
        "host": Column(pl.Utf8, Check.str_matches(r"^[a-z0-9.-]+$")),
    },
    strict=True,
    ordered=True,
)


def validate_events(frame: pl.DataFrame) -> pl.DataFrame:
    """Return ``frame`` if it satisfies the contract, else raise SchemaError."""
    return EVENT_SCHEMA.validate(frame)
