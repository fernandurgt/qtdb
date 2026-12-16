"""Deterministic synthetic event generation at scale (NumPy -> Polars).

Generation is vectorised and *conditionally coherent*: fields are not
sampled independently, because independent sampling creates impossible
assets (ML-KEM with TLS 1.0, RSA with a 256-bit key, a rule whose
severity contradicts the rules engine). The dependency order is:

    profile -> rule -> severity (fixed by the rule, core RULES)
            -> key algorithm -> key size (valid for that algorithm)
            -> TLS version (legacy only for the legacy-TLS rule;
               post-quantum assets always negotiate TLS 1.3)

Same seed + same row count => byte-identical frame, which is what makes
the benchmark and the tests meaningful. The estate is simulated; owner
e-mails and hostnames are synthetic and masked before persistence.
"""
from __future__ import annotations

import numpy as np
import polars as pl

from qtdb.data.schema import (
    ENGINES,
    KEY_ALGORITHMS,
    KEY_SIZES_BY_ALGORITHM,
    PROFILES,
    RULE_IDS,
    RULE_SEVERITY,
)

_PROFILE_PREFIX = {"finance": "FIN", "healthcare": "HOSP", "logistics": "MNL"}
# Declared sampling weights (simulated estate shape, not measurements).
_PROFILE_W = [0.40, 0.35, 0.25]
_ENGINE_W = [0.22, 0.30, 0.18, 0.14, 0.10, 0.06]
# Rule mix. Severity follows the rule: critical 8% (NET), high 67%
# (TLS/ENC/PRIV), medium 25% (AUTH). There is no low-severity rule in
# the core engine, so synthetic findings have no low severity either.
_RULE_W = [0.18, 0.27, 0.08, 0.25, 0.22]  # TLS, ENC, NET, AUTH, PRIV
_KEY_W = [0.68, 0.24, 0.05, 0.03]  # classical-heavy, little PQC — the point
_RSA_SIZE_W = [0.68, 0.21, 0.11]  # 2048 / 3072 / 4096


def _choice(rng: np.random.Generator, values: tuple[str, ...],
            weights: list[float], rows: int) -> np.ndarray:
    codes = rng.choice(len(values), size=rows, p=weights)
    return np.asarray(values, dtype=object)[codes]


def generate_events(rows: int, seed: int = 20261216) -> pl.DataFrame:
    """Generate ``rows`` synthetic crypto-finding events, deterministically."""
    if rows < 1:
        raise ValueError("rows must be >= 1")
    rng = np.random.default_rng(seed)

    profile = _choice(rng, PROFILES, _PROFILE_W, rows)
    engine = _choice(rng, ENGINES, _ENGINE_W, rows)
    rule_id = _choice(rng, RULE_IDS, _RULE_W, rows)
    severity = np.array([RULE_SEVERITY[r] for r in rule_id], dtype=object)
    key_algorithm = _choice(rng, KEY_ALGORITHMS, _KEY_W, rows)

    # Key size is determined by the algorithm, never sampled freely.
    key_size = np.empty(rows, dtype=np.int64)
    for algo, sizes in KEY_SIZES_BY_ALGORITHM.items():
        mask = key_algorithm == algo
        if len(sizes) == 1:
            key_size[mask] = sizes[0]
        else:
            key_size[mask] = rng.choice(
                np.array(sizes, dtype=np.int64), size=int(mask.sum()),
                p=_RSA_SIZE_W,
            )

    # TLS is coherent with the finding and the key algorithm:
    # legacy TLS only where the legacy-TLS rule fired; PQC assets
    # negotiate TLS 1.3; everything else is TLS 1.2/1.3.
    tls_version = np.where(
        rng.random(rows) < 0.65, "TLSv1.2", "TLSv1.3"
    ).astype(object)
    legacy = rule_id == "QTDB-TLS-001"
    tls_version[legacy] = np.where(
        rng.random(int(legacy.sum())) < 0.4, "TLSv1.0", "TLSv1.1"
    )
    pqc = np.array([k.startswith("ML-") for k in key_algorithm])
    # A PQC asset cannot carry the legacy-TLS finding: resample those
    # events as classical RSA so rule, TLS and algorithm agree.
    conflict = pqc & legacy
    if conflict.any():
        key_algorithm[conflict] = "RSA"
        key_size[conflict] = rng.choice(
            np.array(KEY_SIZES_BY_ALGORITHM["RSA"], dtype=np.int64),
            size=int(conflict.sum()), p=_RSA_SIZE_W,
        )
        pqc = np.array([k.startswith("ML-") for k in key_algorithm])
    tls_version[pqc] = "TLSv1.3"

    db_number = rng.integers(1, 20_000, size=rows)
    db_id = np.array(
        [f"{_PROFILE_PREFIX[p]}-{n:05d}" for p, n in zip(profile, db_number)],
        dtype=object,
    )
    owner_number = rng.integers(1, 5_000, size=rows)
    owner_email = np.array(
        [f"owner{n:04d}@simulated.example" for n in owner_number], dtype=object
    )
    host = np.array(
        [f"db-{n:05d}.simulated.internal" for n in db_number], dtype=object
    )

    return pl.DataFrame(
        {
            "event_id": np.arange(rows, dtype=np.int64),
            "profile": profile,
            "db_id": db_id,
            "engine": engine,
            "severity": severity,
            "rule_id": rule_id,
            "key_algorithm": key_algorithm,
            "key_size": key_size,
            "tls_version": tls_version,
            "criticality": rng.integers(1, 6, size=rows, dtype=np.int64),
            "records_exposed": rng.lognormal(mean=9.0, sigma=1.6, size=rows)
            .astype(np.int64),
            "retention_years_x": rng.integers(1, 81, size=rows, dtype=np.int64),
            "migration_years_y": rng.integers(1, 8, size=rows, dtype=np.int64),
            "observed_day_offset": rng.integers(0, 365, size=rows, dtype=np.int64),
            "owner_email": owner_email,
            "host": host,
        }
    )
