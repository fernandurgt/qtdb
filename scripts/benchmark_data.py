"""Reproducible data-engineering benchmark for qtdb.

Generates deterministic synthetic crypto-finding events, validates them
against the Pandera schema contract, masks identifiers, writes a
Hive-partitioned Parquet lake (zstd), answers analytical SQL with DuckDB
and verifies the SHA-256 integrity manifest — timing every stage.

Usage (from the repository root):
    python scripts/benchmark_data.py [--rows 1000000] [--seed 20261216]
                                     [--output benchmark.json]
                                     [--data-dir data/lake]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from qtdb.data.config import DataPipelineConfig  # noqa: E402
from qtdb.data.pipeline import run_benchmark  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=1_000_000)
    parser.add_argument("--seed", type=int, default=20261216)
    parser.add_argument("--output", default=str(ROOT / "benchmark.json"))
    parser.add_argument("--data-dir", default=str(ROOT / "data" / "lake"))
    args = parser.parse_args()

    config = DataPipelineConfig(
        rows=args.rows, seed=args.seed, output_dir=Path(args.data_dir)
    )
    result = run_benchmark(config)
    output = Path(args.output)
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    print(f"rows={result['rows']:,} partitions={result['partitions']} "
          f"parquet={result['parquet_bytes']:,} bytes "
          f"({result['bytes_per_row']} B/row)")
    for stage in result["stages"]:
        print(f"  {stage['stage']:<42} {stage['seconds']:>8.3f}s  "
              f"{stage['rows_per_second']:>10,} rows/s")
    print(f"total={result['total_seconds']}s "
          f"({result['total_rows_per_second']:,} rows/s end-to-end) "
          f"integrity_verified={result['integrity']['verified']}")
    print(f"Wrote {output}")


if __name__ == "__main__":
    main()
