"""SIMULATED enterprise profiles for qtdb.

The data is static and therefore 100% deterministic. No real data is used.
Each row describes a critical database and its cryptographic/hardening posture.
"""
from __future__ import annotations

import pandas as pd

LABEL = "SIMULATED"

PROFILE_NAMES: tuple[str, ...] = (
    "Financial Institution",
    "Hospital & Healthcare Group",
    "Multinational & Logistics",
)

# Stable machine identifiers for APIs/URLs. Display names are presentation
# text (they may be translated or reworded); slugs are the contract that the
# snapshot, the Java API and the frontend key on. Never derive a slug from
# the display name at runtime — add an explicit entry here instead.
PROFILE_SLUGS: dict[str, str] = {
    "Financial Institution": "finance",
    "Hospital & Healthcare Group": "healthcare",
    "Multinational & Logistics": "logistics",
}

COLUMNS: list[str] = [
    "db_id", "db_name", "engine", "version", "tls_version", "cipher_suite",
    "key_algorithm", "key_size", "tde_enabled", "public_exposure",
    "weak_password_hashes", "excessive_privileges", "retention_years_x",
    "migration_years_y", "criticality", "data_label",
]

_PREFIX = {
    "Financial Institution": "FIN",
    "Hospital & Healthcare Group": "HOSP",
    "Multinational & Logistics": "MNL",
}

_GCM = "ECDHE-RSA-AES256-GCM-SHA384"
_GCM128 = "ECDHE-RSA-AES128-GCM-SHA256"
_ECDSA = "ECDHE-ECDSA-AES256-GCM-SHA384"
_TLS13 = "TLS_AES_256_GCM_SHA384"
_LEGACY = "AES256-SHA"

# (db_name, engine, version, tls, cipher, key_algo, key_size, tde, public, weak_hash,
#  excess_priv, retention_x, migration_y, criticality 1-5)
_ROWS: dict[str, list[tuple]] = {
    "Financial Institution": [
        ("Oracle_Core_Banking", "Oracle", "19c", "TLSv1.2", _GCM, "RSA", 2048, True, False, False, True, 15, 4, 5),
        ("PostgreSQL_Payments", "PostgreSQL", "15", "TLSv1.2", _GCM128, "RSA", 2048, False, False, True, True, 12, 3, 5),
        ("Snowflake_CRM_Credit", "Snowflake", "managed", "TLSv1.3", _TLS13, "ECDSA", 256, True, False, False, False, 10, 2, 4),
        ("MongoDB_Digital_Channels", "MongoDB", "6.0", "TLSv1.0", _LEGACY, "RSA", 2048, False, True, True, False, 7, 2, 3),
    ],
    "Hospital & Healthcare Group": [
        ("Oracle_EHR_Clinical_Records", "Oracle", "19c", "TLSv1.2", _GCM, "RSA", 2048, True, False, False, True, 50, 5, 5),
        ("PostgreSQL_Genomics_Research", "PostgreSQL", "14", "TLSv1.2", _GCM128, "RSA", 2048, False, False, True, True, 80, 3, 4),
        ("SQLServer_Pharmacy_Logistics", "SQL Server", "2019", "TLSv1.1", _LEGACY, "RSA", 2048, False, False, False, True, 12, 2, 4),
        ("MongoDB_Patient_Portal", "MongoDB", "5.0", "TLSv1.2", _GCM, "RSA", 2048, False, True, True, False, 30, 2, 3),
    ],
    "Multinational & Logistics": [
        ("SQLServer_ERP_Global", "SQL Server", "2019", "TLSv1.2", _GCM, "RSA", 2048, True, False, False, True, 10, 4, 5),
        ("PostgreSQL_Supply_Chain", "PostgreSQL", "15", "TLSv1.3", _TLS13, "ECDSA", 256, False, False, False, False, 8, 2, 4),
        ("Snowflake_CRM_Sales", "Snowflake", "managed", "TLSv1.3", _TLS13, "ECDSA", 256, True, False, False, False, 7, 2, 3),
        ("Redis_IoT_Telemetry", "Redis", "7.0", "TLSv1.0", _LEGACY, "RSA", 2048, False, True, False, False, 3, 1, 3),
        ("PostgreSQL_Intellectual_Property", "PostgreSQL", "14", "TLSv1.2", _GCM, "RSA", 3072, False, False, True, True, 25, 3, 5),
    ],
}


def list_profiles() -> list[str]:
    """Names of the available enterprise profiles."""
    return list(PROFILE_NAMES)


def profile_slug(name: str) -> str:
    """Stable slug (API/URL identifier) for profile `name`."""
    if name not in PROFILE_SLUGS:
        raise ValueError(f"Unknown profile: {name!r}. Options: {list(PROFILE_NAMES)}")
    return PROFILE_SLUGS[name]


def get_profile(name: str) -> pd.DataFrame:
    """Return the simulated inventory for profile `name` (deterministic)."""
    if name not in _ROWS:
        raise ValueError(f"Unknown profile: {name!r}. Options: {list(PROFILE_NAMES)}")
    prefix = _PREFIX[name]
    records = []
    for i, row in enumerate(_ROWS[name], start=1):
        records.append((f"{prefix}-{i:02d}", *row, LABEL))
    return pd.DataFrame.from_records(records, columns=COLUMNS)
