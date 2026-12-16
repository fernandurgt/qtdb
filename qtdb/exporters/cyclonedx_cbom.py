"""Export the cryptographic inventory as a CycloneDX 1.6 CBOM (JSON)."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

import pandas as pd

from qtdb import __version__

_PQ_LEVELS = {"ML-KEM": {512: 1, 768: 3, 1024: 5}, "ML-DSA": {44: 2, 65: 3, 87: 5}}


def _algorithm_component(row: pd.Series) -> dict:
    algo = str(row["key_algorithm"]).upper()
    size = int(row["key_size"])
    classical = row["pq_status"] != "post_quantum"
    if classical:
        level = 0
    else:
        level = _PQ_LEVELS.get(algo, {}).get(size, 1)
    primitive = {"RSA": "pke", "ECDSA": "signature", "ML-KEM": "kem",
                 "ML-DSA": "signature", "SLH-DSA": "signature"}.get(algo, "unknown")
    # cryptoFunctions must match the primitive: a KEM does not sign and
    # RSA key transport (pke) is encrypt/decrypt, not sign/verify.
    crypto_functions = {
        "pke": ["encrypt", "decrypt"],
        "kem": ["encapsulate", "decapsulate"],
        "signature": ["sign", "verify"],
    }.get(primitive, [])
    props: dict = {
        "primitive": primitive,
        "parameterSetIdentifier": str(size),
        "cryptoFunctions": crypto_functions,
        "nistQuantumSecurityLevel": level,
    }
    if algo == "ECDSA" and size == 256:
        props["curve"] = "secp256r1"
    return {
        "type": "cryptographic-asset",
        "bom-ref": f"crypto/algo/{row['db_id']}",
        "name": f"{algo}-{size}",
        "cryptoProperties": {"assetType": "algorithm", "algorithmProperties": props},
    }


def _protocol_component(row: pd.Series) -> dict:
    return {
        "type": "cryptographic-asset",
        "bom-ref": f"crypto/proto/{row['db_id']}",
        "name": f"TLS {str(row['tls_version']).replace('TLSv', '')}",
        "cryptoProperties": {
            "assetType": "protocol",
            "protocolProperties": {
                "type": "tls",
                "version": str(row["tls_version"]).replace("TLSv", ""),
                "cipherSuites": [{"name": str(row["cipher_suite"])}],
            },
        },
    }


def build_cbom(inventory: pd.DataFrame, profile: str, label: str = "SIMULATED",
               timestamp: str | None = None) -> dict:
    """Build the CycloneDX 1.6 CBOM document for the inventory."""
    ts = timestamp or datetime.now(timezone.utc).isoformat(timespec="seconds")
    components: list[dict] = []
    dependencies: list[dict] = []
    for _, row in inventory.iterrows():
        db_ref = f"db/{row['db_id']}"
        algo, proto = _algorithm_component(row), _protocol_component(row)
        components.append({
            "type": "application", "bom-ref": db_ref, "name": row["db_name"],
            "description": f"{row['engine']} database (simulated inventory asset)",
            "properties": [
                {"name": "qtdb:retention_years_x", "value": str(row["retention_years_x"])},
                {"name": "qtdb:migration_years_y", "value": str(row["migration_years_y"])},
                {"name": "qtdb:pq_status", "value": str(row["pq_status"])},
            ],
        })
        components.extend([algo, proto])
        dependencies.append({"ref": db_ref, "dependsOn": [algo["bom-ref"], proto["bom-ref"]]})
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "serialNumber": f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, 'qtdb/' + profile)}",
        "version": 1,
        "metadata": {
            "timestamp": ts,
            "tools": {"components": [{"type": "application", "name": "qtdb", "version": __version__}]},
            "properties": [{"name": "qtdb:data_label", "value": label},
                           {"name": "qtdb:profile", "value": profile}],
        },
        "components": components,
        "dependencies": dependencies,
    }


def to_json(cbom: dict) -> str:
    """Serialise the CBOM as readable JSON."""
    return json.dumps(cbom, indent=2, ensure_ascii=False)
