"""Strict pipeline configuration (Pydantic v2, no eval, no pickle)."""
from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_ROWS = 5_000_000


class DataPipelineConfig(BaseModel):
    """Validated knobs for synthetic generation + benchmark.

    Unknown fields are rejected and every numeric bound is explicit, so a
    typo in a config file fails loudly instead of silently generating the
    wrong estate.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    rows: int = Field(default=1_000_000, ge=1_000, le=MAX_ROWS)
    seed: int = Field(default=20261216, ge=0, le=2**32 - 1)
    output_dir: Path = Path("data/lake")
    compression: str = "zstd"
    compression_level: int = Field(default=3, ge=1, le=22)

    @field_validator("compression")
    @classmethod
    def _compression_allowlist(cls, value: str) -> str:
        if value not in {"zstd", "snappy", "gzip", "lz4"}:
            raise ValueError(f"compression not allowlisted: {value!r}")
        return value

    @field_validator("output_dir")
    @classmethod
    def _no_parent_escape(cls, value: Path) -> Path:
        if ".." in value.parts:
            raise ValueError("output_dir must not contain '..'")
        return value
