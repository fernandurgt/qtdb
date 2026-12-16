"""FAIR / Monte Carlo risk model: caps, vulnerability, determinism, ranking."""
import numpy as np
import pandas as pd

from datasets.mock_enterprise_dbs import get_profile
from qtdb.core.pqc_analyzer import build_inventory
from qtdb.core.risk_model import (
    investment_ranking,
    load_assumptions,
    percentiles,
    regulatory_cap,
    simulate_profile,
    vulnerability,
)
from qtdb.core.rules_engine import evaluate

ASSUMPTIONS = load_assumptions()
PROFILE = "Financial Institution"


def _pipeline(profile=PROFILE):
    raw = get_profile(profile)
    inventory = build_inventory(raw)
    findings = evaluate(raw, timestamp="2026-12-16T00:00:00+00:00")
    return inventory, findings


def test_regulatory_cap_uses_larger_of_fixed_or_percentage():
    caps = ASSUMPTIONS["regulatory_caps"]
    cfg = ASSUMPTIONS["profiles"][PROFILE]  # revenue 3bn, GDPR 4% = 120M
    assert regulatory_cap(cfg, caps) == 120_000_000.0
    small = {"annual_revenue_eur": 10_000_000, "regimes": ["gdpr"]}
    assert regulatory_cap(small, caps) == 20_000_000.0  # fixed floor wins


def test_vulnerability_base_cap_and_remediation():
    vcfg = ASSUMPTIONS["vulnerability"]
    empty = pd.DataFrame(columns=["severity"])
    assert vulnerability(empty, vcfg) == vcfg["base"]
    many = pd.DataFrame({"severity": ["critical"] * 10})
    assert vulnerability(many, vcfg) == vcfg["cap"]
    assert vulnerability(many, vcfg, remediated=True) == vcfg["base"]
    one = pd.DataFrame({"severity": ["high"]})
    assert vulnerability(one, vcfg) == vcfg["base"] + vcfg["severity_weight"]["high"]


def test_percentiles_ordering():
    p = percentiles(np.arange(1001, dtype=float))
    assert p["p10"] < p["p50"] < p["p90"]
    assert p["p50"] == 500.0


def test_simulation_is_deterministic_with_fixed_seed():
    inventory, findings = _pipeline()
    _, total_a = simulate_profile(inventory, findings, PROFILE, ASSUMPTIONS)
    _, total_b = simulate_profile(inventory, findings, PROFILE, ASSUMPTIONS)
    assert np.array_equal(total_a, total_b)
    assert len(total_a) == ASSUMPTIONS["simulation"]["iterations"]


def test_remediation_reduces_expected_loss():
    inventory, findings = _pipeline()
    _, total_now = simulate_profile(inventory, findings, PROFILE, ASSUMPTIONS)
    _, total_rem = simulate_profile(
        inventory, findings, PROFILE, ASSUMPTIONS, remediated=True
    )
    assert percentiles(total_rem)["p50"] < percentiles(total_now)["p50"]
    assert total_rem.mean() < total_now.mean()


def test_per_database_percentiles_are_ordered_and_positive():
    inventory, findings = _pipeline()
    risk, _ = simulate_profile(inventory, findings, PROFILE, ASSUMPTIONS)
    assert (risk["ale_p10"] <= risk["ale_p50"]).all()
    assert (risk["ale_p50"] <= risk["ale_p90"]).all()
    assert (risk["ale_p50"] > 0).all()
    assert risk["vulnerability"].between(0, ASSUMPTIONS["vulnerability"]["cap"]).all()


def test_investment_ranking_sorted_by_reduction_per_day():
    inventory, findings = _pipeline()
    risk_now, _ = simulate_profile(inventory, findings, PROFILE, ASSUMPTIONS)
    risk_rem, _ = simulate_profile(
        inventory, findings, PROFILE, ASSUMPTIONS, remediated=True
    )
    ranking = investment_ranking(risk_now, risk_rem, findings)
    assert list(ranking["reduction_per_day"]) == sorted(
        ranking["reduction_per_day"], reverse=True
    )
    assert (ranking["reduction_p50"] >= 0).all()
    assert (ranking["effort_days_total"] >= 0).all()
