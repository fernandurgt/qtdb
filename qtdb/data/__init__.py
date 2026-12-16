"""Columnar data-engineering layer: synthetic scale, validation, integrity.

Phase 1.5: the data is still simulated, but the handling is real —
deterministic generation, schema contracts at the boundary, privacy
masking before persistence, partitioned Parquet (zstd), DuckDB SQL
analytics over Arrow/Parquet and a SHA-256 integrity manifest.
"""
from qtdb.data.config import DataPipelineConfig
from qtdb.data.generate import generate_events
from qtdb.data.pipeline import run_benchmark
from qtdb.data.schema import validate_events
from qtdb.data.security import mask_sensitive, verify_manifest

__all__ = [
    "DataPipelineConfig",
    "generate_events",
    "mask_sensitive",
    "run_benchmark",
    "validate_events",
    "verify_manifest",
]
