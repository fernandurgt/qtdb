"""Partitioned Parquet lake (PyArrow) + DuckDB SQL analytics.

Layout: ``<root>/profile=<p>/severity=<s>/*.parquet`` (Hive partitioning),
zstd compression. DuckDB reads the whole tree with partition pruning, so
analytical SQL never needs to load the estate into Python memory.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import duckdb
import polars as pl
import pyarrow as pa
import pyarrow.dataset as pads

PARTITION_COLUMNS = ["profile", "severity"]


def write_partitioned(frame: pl.DataFrame, root: Path,
                      compression: str = "zstd",
                      compression_level: int = 3) -> list[Path]:
    """Write masked events as Hive-partitioned Parquet; return file list."""
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    table = frame.to_arrow()
    pads.write_dataset(
        table,
        base_dir=str(root),
        format="parquet",
        partitioning=pads.partitioning(
            pa.schema([(c, pa.string()) for c in PARTITION_COLUMNS]),
            flavor="hive",
        ),
        existing_data_behavior="overwrite_or_ignore",
        file_options=pads.ParquetFileFormat().make_write_options(
            compression=compression,
            compression_level=compression_level,
        ),
    )
    return sorted(root.rglob("*.parquet"))


def _connect(root: Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(database=":memory:")
    glob = str(root / "**" / "*.parquet").replace("'", "''")
    con.execute(
        f"CREATE VIEW events AS SELECT * FROM "
        f"read_parquet('{glob}', hive_partitioning=true)"
    )
    return con


def analytical_queries(root: Path) -> dict:
    """Real SQL over the Parquet lake: severity mix, Mosca exposure, PQC share."""
    con = _connect(root)
    try:
        by_severity = con.execute(
            "SELECT severity, count(*) AS events, "
            "sum(records_exposed) AS records_exposed "
            "FROM events GROUP BY severity ORDER BY events DESC"
        ).fetchall()
        by_profile = con.execute(
            "SELECT profile, count(*) AS events, "
            "count(DISTINCT db_id) AS databases, "
            "avg(criticality) AS avg_criticality "
            "FROM events GROUP BY profile ORDER BY events DESC"
        ).fetchall()
        mosca = con.execute(
            # Same Mosca semantics as the core: post-quantum assets are
            # never at risk, whatever X+Y says.
            "SELECT count(*) FILTER (WHERE retention_years_x + migration_years_y > 15 "
            "AND key_algorithm NOT LIKE 'ML-%') "
            "AS at_risk_base_z15, count(*) AS total FROM events"
        ).fetchone()
        pqc = con.execute(
            "SELECT count(*) FILTER (WHERE key_algorithm LIKE 'ML-%') AS pqc_events, "
            "count(*) AS total FROM events"
        ).fetchone()
        legacy_tls = con.execute(
            "SELECT count(*) FILTER (WHERE tls_version IN ('TLSv1.0','TLSv1.1')) "
            "AS legacy_tls_events, count(*) AS total FROM events"
        ).fetchone()
    finally:
        con.close()
    return {
        "by_severity": [
            {"severity": s, "events": int(n), "records_exposed": int(r)}
            for s, n, r in by_severity
        ],
        "by_profile": [
            {"profile": p, "events": int(n), "databases": int(d),
             "avg_criticality": round(float(c), 3)}
            for p, n, d, c in by_profile
        ],
        "mosca_at_risk_base_z15": int(mosca[0]),
        "pqc_events": int(pqc[0]),
        "legacy_tls_events": int(legacy_tls[0]),
        "total_events": int(mosca[1]),
    }
