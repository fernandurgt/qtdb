"""Columnar data layer: determinism, schema contract, masking, integrity."""
import polars as pl
import pytest
from pandera.errors import SchemaError
from pydantic import ValidationError

from qtdb.data.config import DataPipelineConfig
from qtdb.data.generate import generate_events
from qtdb.data.lake import analytical_queries, write_partitioned
from qtdb.data.pipeline import run_benchmark
from qtdb.data.schema import validate_events
from qtdb.data.security import (
    build_manifest,
    mask_email,
    mask_host,
    mask_sensitive,
    verify_manifest,
    write_manifest,
)

ROWS = 5_000


def test_generation_is_deterministic_for_same_seed():
    a = generate_events(ROWS, seed=42)
    b = generate_events(ROWS, seed=42)
    assert a.equals(b)
    assert not a.equals(generate_events(ROWS, seed=43))


def test_generated_events_satisfy_schema_contract():
    frame = validate_events(generate_events(ROWS, seed=7))
    assert frame.height == ROWS
    assert frame["event_id"].n_unique() == ROWS


def test_schema_rejects_bad_severity_and_negative_records():
    frame = generate_events(100, seed=1)
    bad_severity = frame.with_columns(
        pl.when(pl.col("event_id") == 0).then(pl.lit("catastrophic"))
        .otherwise(pl.col("severity")).alias("severity")
    )
    with pytest.raises(SchemaError):
        validate_events(bad_severity)
    bad_records = frame.with_columns(
        pl.when(pl.col("event_id") == 0).then(pl.lit(-5))
        .otherwise(pl.col("records_exposed")).alias("records_exposed")
    )
    with pytest.raises(SchemaError):
        validate_events(bad_records)


def test_schema_rejects_unknown_column():
    frame = generate_events(100, seed=1).with_columns(pl.lit("x").alias("extra"))
    with pytest.raises(SchemaError):
        validate_events(frame)


def test_masking_pseudonymises_and_is_deterministic():
    frame = generate_events(ROWS, seed=3)
    masked = mask_sensitive(frame)
    assert masked["owner_email"].str.ends_with("@masked.invalid").all()
    assert masked["host"].str.starts_with("*.").all()
    assert not masked["owner_email"].str.contains("owner").any()
    # Same input -> same pseudonym (joins/group-bys keep working).
    assert mask_email("Owner0001@simulated.example") == \
        mask_email("owner0001@simulated.example")
    assert mask_host("db-00042.simulated.internal") == "*.simulated.internal"
    # Masking does not touch analytical columns.
    assert masked["severity"].equals(frame["severity"])


def test_partitioned_parquet_and_duckdb_queries(tmp_path):
    frame = mask_sensitive(generate_events(ROWS, seed=5))
    files = write_partitioned(frame, tmp_path / "lake")
    assert files and all(f.suffix == ".parquet" for f in files)
    # Hive layout: profile=<p>/severity=<s>/...
    assert any("profile=" in str(f) and "severity=" in str(f) for f in files)
    aggregates = analytical_queries(tmp_path / "lake")
    assert aggregates["total_events"] == ROWS
    assert sum(r["events"] for r in aggregates["by_severity"]) == ROWS
    assert sum(r["events"] for r in aggregates["by_profile"]) == ROWS
    assert 0 <= aggregates["mosca_at_risk_base_z15"] <= ROWS
    assert 0 <= aggregates["pqc_events"] <= ROWS


def test_manifest_detects_tampering(tmp_path):
    frame = mask_sensitive(generate_events(2_000, seed=9))
    root = tmp_path / "lake"
    files = write_partitioned(frame, root)
    write_manifest(root, build_manifest(root, files, rows=2_000, seed=9))
    assert verify_manifest(root) is True
    victim = files[0]
    data = bytearray(victim.read_bytes())
    data[-1] ^= 0xFF
    victim.write_bytes(bytes(data))
    assert verify_manifest(root) is False


def test_config_rejects_out_of_bounds_and_unknown_fields():
    with pytest.raises(ValidationError):
        DataPipelineConfig(rows=10**9)
    with pytest.raises(ValidationError):
        DataPipelineConfig(compression="zip-bomb")
    with pytest.raises(ValidationError):
        DataPipelineConfig(unknown_field=True)


def test_benchmark_pipeline_end_to_end(tmp_path):
    config = DataPipelineConfig(rows=10_000, seed=11,
                                output_dir=tmp_path / "lake")
    result = run_benchmark(config)
    assert result["rows"] == 10_000
    assert result["data_label"] == "SIMULATED"
    assert result["integrity"]["verified"] is True
    assert result["aggregates"]["total_events"] == 10_000
    assert result["total_seconds"] > 0
    assert {s["stage"].split(" ")[0] for s in result["stages"]} == {
        "generate", "validate", "mask", "write", "manifest", "query", "verify"
    }
    # M6: total is the sum of all timed stages, manifest included.
    assert abs(result["total_seconds"]
               - sum(s["seconds"] for s in result["stages"])) < 0.001


def test_synthetic_rule_ids_are_exactly_the_core_rules():
    """A1 regression: no synthetic-only rule IDs."""
    from qtdb.core.rules_engine import RULES
    from qtdb.data.schema import RULE_IDS, RULE_SEVERITY

    assert set(RULE_IDS) == {r.rule_id for r in RULES}
    assert RULE_SEVERITY == {r.rule_id: r.severity for r in RULES}


def test_generation_is_conditionally_coherent():
    """A3 regression: rule->severity, algorithm->key size, TLS coherence."""
    from qtdb.data.schema import KEY_SIZES_BY_ALGORITHM, RULE_SEVERITY

    frame = generate_events(20_000, seed=99)
    for row in frame.iter_rows(named=True):
        assert row["severity"] == RULE_SEVERITY[row["rule_id"]]
        assert row["key_size"] in KEY_SIZES_BY_ALGORITHM[row["key_algorithm"]]
        if row["rule_id"] == "QTDB-TLS-001":
            assert row["tls_version"] in ("TLSv1.0", "TLSv1.1")
            assert not row["key_algorithm"].startswith("ML-")
        else:
            assert row["tls_version"] in ("TLSv1.2", "TLSv1.3")
        if row["key_algorithm"].startswith("ML-"):
            assert row["tls_version"] == "TLSv1.3"


def test_duckdb_mosca_excludes_post_quantum_assets(tmp_path):
    """A2 regression: same Mosca semantics as the core (PQC never at risk)."""
    frame = mask_sensitive(generate_events(20_000, seed=5))
    write_partitioned(frame, tmp_path / "lake")
    aggregates = analytical_queries(tmp_path / "lake")
    expected = frame.filter(
        (pl.col("retention_years_x") + pl.col("migration_years_y") > 15)
        & (~pl.col("key_algorithm").str.starts_with("ML-"))
    ).height
    assert aggregates["mosca_at_risk_base_z15"] == expected
    assert aggregates["pqc_events"] > 0  # exclusion actually bites
