"""Rules engine: detection, evidence, ordering, remediation templates."""
import pandas as pd
import pytest

from datasets.mock_enterprise_dbs import get_profile, list_profiles
from qtdb.core.rules_engine import RULES, SEVERITY_ORDER, evaluate, remediation_sql

TS = "2026-12-16T00:00:00+00:00"


def _clean_db(**overrides):
    row = {
        "db_id": "T-01", "db_name": "Clean_DB", "engine": "PostgreSQL",
        "version": "15", "tls_version": "TLSv1.3",
        "cipher_suite": "TLS_AES_256_GCM_SHA384", "key_algorithm": "ECDSA",
        "key_size": 256, "tde_enabled": True, "public_exposure": False,
        "weak_password_hashes": False, "excessive_privileges": False,
        "retention_years_x": 5, "migration_years_y": 1, "criticality": 3,
        "data_label": "SIMULATED",
    }
    row.update(overrides)
    return pd.DataFrame([row])


def test_clean_database_has_no_findings():
    findings = evaluate(_clean_db(), timestamp=TS)
    assert findings.empty
    assert list(findings.columns)  # schema preserved even when empty


@pytest.mark.parametrize(
    "override,rule_id,severity",
    [
        ({"tls_version": "TLSv1.0"}, "QTDB-TLS-001", "high"),
        ({"tls_version": "TLSv1.1"}, "QTDB-TLS-001", "high"),
        ({"tde_enabled": False}, "QTDB-ENC-002", "high"),
        ({"public_exposure": True}, "QTDB-NET-003", "critical"),
        ({"weak_password_hashes": True}, "QTDB-AUTH-004", "medium"),
        ({"excessive_privileges": True}, "QTDB-PRIV-005", "high"),
    ],
)
def test_each_rule_fires_on_its_condition(override, rule_id, severity):
    findings = evaluate(_clean_db(**override), timestamp=TS)
    assert list(findings["rule_id"]) == [rule_id]
    assert findings.iloc[0]["severity"] == severity


def test_tls12_and_tls13_do_not_fire():
    for tls in ("TLSv1.2", "TLSv1.3"):
        assert evaluate(_clean_db(tls_version=tls), timestamp=TS).empty


def test_findings_sorted_by_severity_then_db():
    for profile in list_profiles():
        findings = evaluate(get_profile(profile), timestamp=TS)
        ranks = [SEVERITY_ORDER[s] for s in findings["severity"]]
        assert ranks == sorted(ranks)


def test_evidence_hash_is_deterministic_and_sensitive():
    a = evaluate(_clean_db(public_exposure=True), timestamp=TS)
    b = evaluate(_clean_db(public_exposure=True), timestamp=TS)
    c = evaluate(_clean_db(public_exposure=True), timestamp="2027-01-01T00:00:00+00:00")
    assert a.iloc[0]["evidence_sha256"] == b.iloc[0]["evidence_sha256"]
    assert a.iloc[0]["evidence_sha256"] != c.iloc[0]["evidence_sha256"]
    assert len(a.iloc[0]["evidence_sha256"]) == 64


def test_every_rule_maps_to_all_frameworks():
    for rule in RULES:
        assert set(rule.controls) == {"NIS2", "DORA", "GDPR", "ISO27001"}
        assert rule.effort_days > 0


def test_remediation_templates_substitute_db_name():
    sql = remediation_sql("QTDB-NET-003", "PostgreSQL", "My_DB")
    assert "pg_hba" in sql
    oracle = remediation_sql("QTDB-TLS-001", "Oracle", "Ora_DB")
    assert "Ora_DB" in oracle
    fallback = remediation_sql("QTDB-TLS-001", "UnknownEngine", "X_DB")
    assert "X_DB" in fallback


def test_mock_profiles_produce_findings():
    counts = {p: len(evaluate(get_profile(p), timestamp=TS)) for p in list_profiles()}
    assert all(n > 0 for n in counts.values())
