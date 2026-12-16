"""End-to-end benchmark: generate -> validate -> mask -> persist -> query.

Every number returned here is measured on the machine that ran it with
``time.perf_counter``. Nothing is estimated or hard-coded; re-running on
other hardware produces that hardware's numbers.
"""
from __future__ import annotations

import platform
import time
from pathlib import Path

import duckdb
import polars as pl
import pyarrow as pa

from qtdb.data.config import DataPipelineConfig
from qtdb.data.generate import generate_events
from qtdb.data.lake import analytical_queries, write_partitioned
from qtdb.data.schema import validate_events
from qtdb.data.security import (
    build_manifest,
    mask_sensitive,
    verify_manifest,
    write_manifest,
)


def _stage(name: str, rows: int, seconds: float) -> dict:
    return {
        "stage": name,
        "seconds": round(seconds, 4),
        "rows_per_second": int(rows / seconds) if seconds > 0 else rows,
    }


def run_benchmark(config: DataPipelineConfig) -> dict:
    """Run the full columnar pipeline and return measured metrics."""
    stages: list[dict] = []
    root = Path(config.output_dir)

    start = time.perf_counter()
    frame = generate_events(config.rows, seed=config.seed)
    stages.append(_stage("generate (numpy->polars)", config.rows,
                         time.perf_counter() - start))

    start = time.perf_counter()
    validate_events(frame)
    stages.append(_stage("validate (pandera schema)", config.rows,
                         time.perf_counter() - start))

    start = time.perf_counter()
    masked = mask_sensitive(frame)
    stages.append(_stage("mask (sha256 pseudonyms)", config.rows,
                         time.perf_counter() - start))

    start = time.perf_counter()
    files = write_partitioned(masked, root, config.compression,
                              config.compression_level)
    stages.append(_stage("write (parquet zstd, partitioned)", config.rows,
                         time.perf_counter() - start))

    start = time.perf_counter()
    manifest = build_manifest(root, files, rows=config.rows, seed=config.seed)
    write_manifest(root, manifest)
    stages.append(_stage("manifest (sha256 chain, write)", config.rows,
                         time.perf_counter() - start))

    start = time.perf_counter()
    aggregates = analytical_queries(root)
    stages.append(_stage("query (duckdb sql over parquet)", config.rows,
                         time.perf_counter() - start))

    start = time.perf_counter()
    integrity_ok = verify_manifest(root)
    stages.append(_stage("verify (sha256 manifest)", config.rows,
                         time.perf_counter() - start))

    total_seconds = round(sum(s["seconds"] for s in stages), 4)
    parquet_bytes = sum(f.stat().st_size for f in files)
    return {
        "data_label": "SIMULATED",
        "rows": config.rows,
        "seed": config.seed,
        "columns": frame.width,
        "format": "Apache Parquet (Hive-partitioned by profile/severity)",
        "compression": f"{config.compression} level {config.compression_level}",
        "partitions": len(files),
        "parquet_bytes": parquet_bytes,
        "bytes_per_row": round(parquet_bytes / config.rows, 2),
        "stages": stages,
        "total_seconds": total_seconds,
        "total_rows_per_second": int(config.rows / total_seconds),
        "aggregates": aggregates,
        "integrity": {
            "algorithm": "sha256",
            "manifest_sha256": manifest["manifest_sha256"],
            "verified": integrity_ok,
        },
        "stack": {
            "python": platform.python_version(),
            "polars": pl.__version__,
            "pyarrow": pa.__version__,
            "duckdb": duckdb.__version__,
        },
        "note": "Measured on the machine that ran scripts/benchmark_data.py; "
                "simulated data, single-node, not a production claim.",
    }
