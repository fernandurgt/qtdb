"""Modelo FAIR (LEF x LM) com Monte Carlo vetorizado em NumPy.

Saída: perda anual esperada em P10 / P50 / P90 por base e consolidada por perfil.
Todas as premissas vêm de datasets/assumptions.yaml. Estimativas são modelos de decisão
baseados em premissas declaradas, não previsões.
"""
from __future__ import annotations

import zlib
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ASSUMPTIONS = ROOT / "datasets" / "assumptions.yaml"


def load_assumptions(path: Path | str | None = None) -> dict:
    """Carrega as premissas auditáveis (YAML)."""
    with open(path or DEFAULT_ASSUMPTIONS, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def regulatory_cap(profile_cfg: dict, caps: dict) -> float:
    """Teto sancionatório de referência: maior valor entre os regimes aplicáveis."""
    revenue = float(profile_cfg["annual_revenue_eur"])
    values = [
        max(float(caps[r]["fixed_eur"]), float(caps[r]["pct_revenue"]) * revenue)
        for r in profile_cfg["regimes"]
    ]
    return max(values)


def vulnerability(db_findings: pd.DataFrame, vcfg: dict, remediated: bool = False) -> float:
    """Probabilidade de a ameaça vencer o controle (base + pesos por severidade)."""
    base = float(vcfg["base"])
    if remediated or db_findings.empty:
        return base
    weights = vcfg["severity_weight"]
    total = base + sum(float(weights[s]) for s in db_findings["severity"])
    return min(total, float(vcfg["cap"]))


def _tri(rng: np.random.Generator, spec: dict, n: int) -> np.ndarray:
    return rng.triangular(float(spec["min"]), float(spec["mode"]), float(spec["max"]), n)


def simulate_db(rng: np.random.Generator, cfg: dict, vuln: float, criticality: int,
                cap: float, n: int) -> tuple[np.ndarray, np.ndarray]:
    """Simula n iterações de perda anual esperada (ALE = LEF x LM) de uma base."""
    lef = _tri(rng, cfg["tef"], n) * vuln
    primary = _tri(rng, cfg["response_cost_eur"], n) \
        + _tri(rng, cfg["downtime_hours"], n) * float(cfg["hourly_downtime_cost_eur"])
    secondary = _tri(rng, cfg["churn_cac_eur"], n) \
        + _tri(rng, cfg["regulatory_fraction"], n) * cap
    lm = (primary + secondary) * (criticality / 5.0)
    return lef * lm, lef


def percentiles(samples: np.ndarray) -> dict[str, float]:
    """P10 / P50 / P90 e média."""
    p10, p50, p90 = np.percentile(samples, [10, 50, 90])
    return {"p10": float(p10), "p50": float(p50), "p90": float(p90), "mean": float(samples.mean())}


def simulate_profile(inventory: pd.DataFrame, findings: pd.DataFrame, profile: str,
                     assumptions: dict, remediated: bool = False) -> tuple[pd.DataFrame, np.ndarray]:
    """Simula todas as bases do perfil; devolve tabela por base e amostras consolidadas.

    A semente é fixa por base: a comparação antes/depois da remediação usa números
    aleatórios comuns, então a redução de risco medida não é ruído de simulação.
    """
    sim = assumptions["simulation"]
    n, seed = int(sim["iterations"]), int(sim["seed"])
    cfg = assumptions["profiles"][profile]
    cap = regulatory_cap(cfg, assumptions["regulatory_caps"])

    total = np.zeros(n)
    rows: list[dict] = []
    for _, db in inventory.iterrows():
        db_findings = findings[findings["db_id"] == db["db_id"]]
        vuln = vulnerability(db_findings, assumptions["vulnerability"], remediated)
        rng = np.random.default_rng(seed + zlib.crc32(str(db["db_id"]).encode("utf-8")))
        ale, lef = simulate_db(rng, cfg, vuln, int(db["criticality"]), cap, n)
        total += ale
        p = percentiles(ale)
        rows.append({
            "db_id": db["db_id"], "db_name": db["db_name"],
            "ale_p10": p["p10"], "ale_p50": p["p50"], "ale_p90": p["p90"],
            "ale_mean": p["mean"], "vulnerability": vuln,
            "lef_p50": float(np.percentile(lef, 50)),
        })
    return pd.DataFrame(rows), total


def investment_ranking(current: pd.DataFrame, remediated: pd.DataFrame,
                       findings: pd.DataFrame) -> pd.DataFrame:
    """Ranking de investimento: redução de risco (P50) por dia de esforço de remediação."""
    m = current[["db_id", "db_name", "ale_p50"]].merge(
        remediated[["db_id", "ale_p50"]], on="db_id", suffixes=("", "_rem"))
    m["reduction_p50"] = m["ale_p50"] - m["ale_p50_rem"]
    if findings.empty:
        m["effort_days_total"] = 0.0
    else:
        effort = findings.groupby("db_id")["effort_days"].sum().rename("effort_days_total")
        m = m.merge(effort, on="db_id", how="left").fillna({"effort_days_total": 0.0})
    m["reduction_per_day"] = np.where(m["effort_days_total"] > 0, m["reduction_p50"] / m["effort_days_total"], 0.0)
    return m.sort_values("reduction_per_day", ascending=False).reset_index(drop=True)
