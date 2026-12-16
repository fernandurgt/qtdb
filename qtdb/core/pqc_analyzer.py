"""Inventário criptográfico e Teorema de Mosca (X + Y > Z) multi-cenário.

X = anos de sigilo exigido do dado; Y = anos para migrar o ativo;
Z = anos até um adversário quântico relevante (cenário configurável, não é previsão).
Se X + Y > Z, o ativo com criptografia assimétrica clássica já está em risco.
"""
from __future__ import annotations

import pandas as pd

CLASSICAL = {"RSA", "ECDSA", "ECDH", "DH", "DSA"}
POST_QUANTUM = {"ML-KEM", "ML-DSA", "SLH-DSA"}

INVENTORY_COLUMNS = [
    "db_id", "db_name", "engine", "tls_version", "cipher_suite", "key_algorithm",
    "key_size", "pq_status", "retention_years_x", "migration_years_y", "criticality",
]


def classify_algorithm(name: str) -> str:
    """Classifica o algoritmo de chave pública quanto à resistência quântica."""
    algo = name.upper()
    if algo in POST_QUANTUM:
        return "post_quantum"
    if algo in CLASSICAL:
        return "classical_vulnerable"
    return "unknown"


def build_inventory(df: pd.DataFrame) -> pd.DataFrame:
    """Constrói o inventário criptográfico a partir do perfil de bases."""
    inv = df.copy()
    inv["pq_status"] = inv["key_algorithm"].map(classify_algorithm)
    return inv[INVENTORY_COLUMNS].reset_index(drop=True)


def mosca_analysis(inventory: pd.DataFrame, scenarios: dict[str, float]) -> pd.DataFrame:
    """Avalia X + Y > Z em cada cenário.

    Colunas adicionadas: total_xy, e para cada cenário `at_risk_<nome>` e `slack_<nome>`
    (Z - (X + Y); negativo = migração já atrasada).
    """
    out = inventory.copy()
    out["total_xy"] = out["retention_years_x"] + out["migration_years_y"]
    vulnerable = out["pq_status"] != "post_quantum"
    for name, z in scenarios.items():
        out[f"slack_{name}"] = float(z) - out["total_xy"]
        out[f"at_risk_{name}"] = vulnerable & (out["total_xy"] > float(z))
    return out


def mosca_summary(mosca: pd.DataFrame, scenarios: dict[str, float]) -> dict[str, int]:
    """Quantidade de ativos em risco por cenário."""
    return {name: int(mosca[f"at_risk_{name}"].sum()) for name in scenarios}
