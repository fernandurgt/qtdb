"""Arrow <-> pandas interoperability layer.

Polars/Arrow is the fast path for scale work in qtdb. pandas remains the
lingua franca of the wider data ecosystem (notebooks, BI tooling, legacy
pipelines), so qtdb exposes a zero-copy-ish bridge via PyArrow instead of
forcing a rewrite on consumers.

When to use which:
- Polars: generation, validation, masking, aggregation at scale (vectorised,
  multithreaded, lazy). This is qtdb's default.
- pandas: handing results to tools/people that expect a DataFrame, small
  interactive analysis, and libraries that only accept pandas input.
"""
from __future__ import annotations

import pandas as pd
import polars as pl
import pyarrow as pa


def polars_to_pandas(frame: pl.DataFrame) -> pd.DataFrame:
    """Polars -> Arrow -> pandas (types preserved through Arrow)."""
    return frame.to_arrow().to_pandas()


def pandas_to_polars(frame: pd.DataFrame) -> pl.DataFrame:
    """pandas -> Arrow -> Polars."""
    return pl.from_arrow(pa.Table.from_pandas(frame, preserve_index=False))
