"""Compliance coverage mapping and CycloneDX 1.6 CBOM export."""
import json

from datasets.mock_enterprise_dbs import get_profile, list_profiles
from qtdb.core.compliance_map import (
    FRAMEWORKS,
    control_universe,
    coverage_by_db,
    coverage_org,
)
from qtdb.core.pqc_analyzer import build_inventory
from qtdb.core.rules_engine import evaluate
from qtdb.exporters.cyclonedx_cbom import build_cbom, to_json

TS = "2026-12-16T00:00:00+00:00"


def test_control_universe_covers_all_frameworks():
    universe = control_universe()
    assert set(universe) == set(FRAMEWORKS)
    assert all(len(controls) > 0 for controls in universe.values())


def test_coverage_between_0_and_100_and_org_is_mean():
    for profile in list_profiles():
        raw = get_profile(profile)
        inventory = build_inventory(raw)
        findings = evaluate(raw, timestamp=TS)
        coverage = coverage_by_db(findings, inventory)
        for fw in FRAMEWORKS:
            assert coverage[fw].between(0, 100).all()
        org = coverage_org(coverage)
        for fw in FRAMEWORKS:
            assert org[fw] == coverage[fw].mean()


def test_clean_database_has_full_coverage():
    raw = get_profile("Multinational & Logistics")
    inventory = build_inventory(raw)
    findings = evaluate(raw, timestamp=TS)
    coverage = coverage_by_db(findings, inventory)
    clean = coverage[coverage["db_name"] == "Snowflake_CRM_Sales"].iloc[0]
    assert all(clean[fw] == 100.0 for fw in FRAMEWORKS)


def test_cbom_is_cyclonedx_16_with_expected_shape():
    inventory = build_inventory(get_profile("Financial Institution"))
    cbom = build_cbom(inventory, "Financial Institution", timestamp=TS)
    assert cbom["bomFormat"] == "CycloneDX"
    assert cbom["specVersion"] == "1.6"
    assert cbom["serialNumber"].startswith("urn:uuid:")
    # One application + algorithm + protocol component per database.
    assert len(cbom["components"]) == 3 * len(inventory)
    assert len(cbom["dependencies"]) == len(inventory)
    refs = {c["bom-ref"] for c in cbom["components"]}
    for dep in cbom["dependencies"]:
        assert dep["ref"] in refs
        assert all(target in refs for target in dep["dependsOn"])
    props = {p["name"]: p["value"] for p in cbom["metadata"]["properties"]}
    assert props["qtdb:data_label"] == "SIMULATED"


def test_cbom_crypto_assets_carry_quantum_level():
    inventory = build_inventory(get_profile("Financial Institution"))
    cbom = build_cbom(inventory, "Financial Institution", timestamp=TS)
    algorithms = [
        c for c in cbom["components"]
        if c.get("cryptoProperties", {}).get("assetType") == "algorithm"
    ]
    assert algorithms
    for algo in algorithms:
        props = algo["cryptoProperties"]["algorithmProperties"]
        # Classical RSA/ECDSA inventory: no NIST quantum security level.
        assert props["nistQuantumSecurityLevel"] == 0
        assert props["primitive"] in {"pke", "signature"}


def test_cbom_serializes_and_is_deterministic():
    inventory = build_inventory(get_profile("Hospital & Healthcare Group"))
    a = to_json(build_cbom(inventory, "Hospital & Healthcare Group", timestamp=TS))
    b = to_json(build_cbom(inventory, "Hospital & Healthcare Group", timestamp=TS))
    assert a == b
    parsed = json.loads(a)
    assert parsed["metadata"]["timestamp"] == TS


def test_cbom_crypto_functions_match_primitive():
    """A7 regression: a KEM does not sign; RSA-PKE encrypts/decrypts."""
    import pandas as pd

    from qtdb.core.pqc_analyzer import build_inventory as _inv

    raw = get_profile("Financial Institution")
    # Add synthetic PQC rows to exercise kem/signature primitives.
    extra = raw.iloc[[0]].copy()
    extra["db_id"] = "FIN-99"
    extra["db_name"] = "Synthetic_PQC"
    extra["key_algorithm"] = "ML-KEM"
    extra["key_size"] = 768
    inventory = _inv(pd.concat([raw, extra], ignore_index=True))
    cbom = build_cbom(inventory, "Financial Institution", timestamp=TS)
    by_primitive = {}
    for c in cbom["components"]:
        props = c.get("cryptoProperties", {}).get("algorithmProperties")
        if props:
            by_primitive.setdefault(props["primitive"], set()).add(
                tuple(props["cryptoFunctions"]))
    assert by_primitive["pke"] == {("encrypt", "decrypt")}
    assert by_primitive["signature"] == {("sign", "verify")}
    assert by_primitive["kem"] == {("encapsulate", "decapsulate")}
    blob = to_json(cbom)
    assert "Base de dados" not in blob
    assert "classico_vulneravel" not in blob and "pos_quantico" not in blob
