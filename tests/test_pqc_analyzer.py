"""Post-quantum readiness: algorithm classification and Mosca X + Y > Z."""
import pandas as pd

from datasets.mock_enterprise_dbs import get_profile
from qtdb.core.pqc_analyzer import (
    build_inventory,
    classify_algorithm,
    mosca_analysis,
    mosca_summary,
)

SCENARIOS = {"optimistic": 20, "base": 15, "conservative": 10}


def test_classify_algorithm():
    assert classify_algorithm("RSA") == "classical_vulnerable"
    assert classify_algorithm("ecdsa") == "classical_vulnerable"
    assert classify_algorithm("ML-KEM") == "post_quantum"
    assert classify_algorithm("ML-DSA") == "post_quantum"
    assert classify_algorithm("SLH-DSA") == "post_quantum"
    assert classify_algorithm("AES") == "unknown"


def _inventory(rows):
    base = {
        "db_id": "T-01", "db_name": "DB", "engine": "PostgreSQL",
        "tls_version": "TLSv1.2", "cipher_suite": "X", "key_algorithm": "RSA",
        "key_size": 2048, "retention_years_x": 10, "migration_years_y": 5,
        "criticality": 3,
    }
    records = []
    for i, override in enumerate(rows, start=1):
        row = {**base, **override, "db_id": f"T-{i:02d}"}
        records.append(row)
    return build_inventory(pd.DataFrame(records))


def test_mosca_boundary_is_strictly_greater():
    # X + Y == Z is not yet at risk; X + Y == Z + 1 is.
    inv = _inventory([
        {"retention_years_x": 10, "migration_years_y": 5},   # 15 == Z base
        {"retention_years_x": 11, "migration_years_y": 5},   # 16 > 15
    ])
    mosca = mosca_analysis(inv, SCENARIOS)
    assert list(mosca["at_risk_base"]) == [False, True]
    assert list(mosca["slack_base"]) == [0.0, -1.0]


def test_post_quantum_asset_is_never_at_risk():
    inv = _inventory([
        {"key_algorithm": "ML-KEM", "key_size": 768,
         "retention_years_x": 80, "migration_years_y": 5},
    ])
    mosca = mosca_analysis(inv, SCENARIOS)
    assert not mosca.iloc[0]["at_risk_conservative"]
    assert mosca_summary(mosca, SCENARIOS) == {
        "optimistic": 0, "base": 0, "conservative": 0
    }


def test_shorter_horizon_means_more_assets_at_risk():
    inv = build_inventory(get_profile("Hospital & Healthcare Group"))
    summary = mosca_summary(mosca_analysis(inv, SCENARIOS), SCENARIOS)
    assert summary["conservative"] >= summary["base"] >= summary["optimistic"]
    # Long-retention health records: 3 of 4 databases at risk even at Z=20
    # (X+Y = 55, 83, 14, 32 years); all 4 at the conservative Z=10.
    assert summary == {"optimistic": 3, "base": 3, "conservative": 4}
