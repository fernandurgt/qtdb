"""Deterministic frontend snapshot generation."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from generate_snapshot import build_snapshot  # noqa: E402


def test_snapshot_is_deterministic_and_labelled_simulated():
    a = json.dumps(build_snapshot(), ensure_ascii=False, sort_keys=True)
    b = json.dumps(build_snapshot(), ensure_ascii=False, sort_keys=True)
    assert a == b
    snapshot = json.loads(a)
    assert snapshot["data_label"] == "SIMULATED"
    assert "Simulated data" in snapshot["disclaimer"]
    assert len(snapshot["profiles"]) == 3


def test_snapshot_profiles_have_stable_api_slugs():
    """Regression: Java API resolves /api/profiles/{slug}; display names
    are presentation text and must never be the identifier."""
    snapshot = build_snapshot()
    slugs = [p["slug"] for p in snapshot["profiles"]]
    assert slugs == ["finance", "healthcare", "logistics"]
    assert len(set(slugs)) == len(slugs)
    for profile in snapshot["profiles"]:
        assert re.fullmatch(r"[a-z][a-z0-9-]{0,40}", profile["slug"])
        assert profile["name"] != profile["slug"]  # display name preserved


def test_snapshot_user_facing_text_is_english():
    """UI is 100% professional English for the Spanish/EU market: profile
    and asset names, finding titles and scenario keys carry no Portuguese."""
    snapshot = build_snapshot()
    assert [p["name"] for p in snapshot["profiles"]] == [
        "Financial Institution",
        "Hospital & Healthcare Group",
        "Multinational & Logistics",
    ]
    blob = json.dumps(snapshot, ensure_ascii=False)
    for portuguese in (
        "Instituição", "Hospitalar", "Logística", "Transacional", "Pagamentos",
        "Canais", "Credito", "Prontuario", "Genomica", "Farmacia", "Paciente",
        "Comercial", "Telemetria", "Propriedade", "SIMULADO", "otimista",
        "conservador", "reducao", "esforco", "Exposição", "Privilégios",
        "Criptografia em repouso", "senha",
    ):
        assert portuguese not in blob, portuguese
    for profile in snapshot["profiles"]:
        assert set(profile["mosca"]["scenarios_years"]) == {
            "optimistic", "base", "conservative"
        }


def test_snapshot_profiles_are_complete():
    snapshot = build_snapshot()
    for profile in snapshot["profiles"]:
        assert profile["databases"] == len(profile["inventory"])
        assert profile["risk"]["total_now"]["p50"] > 0
        assert (
            profile["risk"]["total_remediated"]["p50"]
            < profile["risk"]["total_now"]["p50"]
        )
        assert sum(profile["severity_counts"].values()) == len(profile["findings"])
        assert profile["cbom"]["specVersion"] == "1.6"
        histogram = profile["risk"]["histogram"]
        assert len(histogram["counts_now"]) == len(histogram["edges_eur"]) - 1
        assert set(profile["coverage"]["organisation_pct"]) == {
            "NIS2", "DORA", "GDPR", "ISO27001"
        }


def test_histogram_counts_plus_overflow_equal_iterations():
    """A5 regression: truncated axis never drops the worst tail."""
    snapshot = build_snapshot()
    for profile in snapshot["profiles"]:
        hist = profile["risk"]["histogram"]
        iterations = profile["risk"]["iterations"]
        assert sum(hist["counts_now"]) + hist["overflow_now"] == iterations
        assert sum(hist["counts_remediated"]) + hist["overflow_remediated"] == iterations


def test_snapshot_coverage_shows_denominators_and_dora_scope():
    snapshot = build_snapshot()
    for profile in snapshot["profiles"]:
        cov = profile["coverage"]
        assert cov["verifiable_controls"] == {
            "NIS2": 3, "DORA": 2, "GDPR": 2, "ISO27001": 6}
        assert "DORA applies to financial entities" in cov["dora_applicability"]
    finance = snapshot["profiles"][0]["coverage"]["dora_applicability"]
    healthcare = snapshot["profiles"][1]["coverage"]["dora_applicability"]
    assert "in scope" in finance and "indicative only" in healthcare


def test_snapshot_no_portuguese_enums_anywhere():
    """A7 regression: artefacts carry English enums only."""
    blob = json.dumps(build_snapshot(), ensure_ascii=False)
    for pt in ("pos_quantico", "classico_vulneravel", "desconhecido",
               "Base de dados"):
        assert pt not in blob
    for profile in build_snapshot()["profiles"]:
        assert {db["pq_status"] for db in profile["inventory"]} <= {
            "classical_vulnerable", "post_quantum", "unknown"}


def test_ui_contract_fields_present_in_snapshot_and_api_fixture():
    """Regression: black screen 'reading NIS2' when a stale artefact
    lacked coverage.verifiable_controls. Every field App.jsx dereferences
    must exist in the snapshot and in the backend API fixture (the API
    serves this exact profile node), and the frontend must normalise
    older cached payloads instead of crashing."""
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    snap = json.loads((root / "frontend/public/snapshot.json").read_text())
    fixture = json.loads(
        (root / "backend/src/test/resources/snapshot.json").read_text())
    assert snap == fixture, "API fixture drifted from frontend snapshot"
    for profile in snap["profiles"]:
        cov = profile["coverage"]
        assert set(cov["verifiable_controls"]) == {
            "NIS2", "DORA", "GDPR", "ISO27001"}
        assert set(cov["organisation_pct"]) == set(cov["verifiable_controls"])
        for row in cov["per_database"]:
            assert {"NIS2", "DORA", "GDPR", "ISO27001"} <= set(row)
        assert profile["risk"]["histogram"]["overflow_now"] >= 0
        assert profile["loss_distribution_fit"]["ks_verdict"]
    app = (root / "frontend/src/App.jsx").read_text()
    assert "normalizeProfile" in app and "isValidProfile" in app
    assert "cache: 'no-cache'" in app
