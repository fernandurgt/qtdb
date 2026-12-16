"""Cobertura dos controles regulatórios avaliados pelo qtdb (NIS2, DORA, GDPR, ISO 27001).

Atenção: a cobertura mede apenas os controles que as regras do qtdb conseguem verificar.
Não equivale a conformidade formal nem a parecer jurídico.
"""
from __future__ import annotations

import pandas as pd

from qtdb.core.rules_engine import RULES, Rule

FRAMEWORKS = ("NIS2", "DORA", "GDPR", "ISO27001")


def control_universe(rules: tuple[Rule, ...] = RULES) -> dict[str, set[str]]:
    """Conjunto de controles verificáveis por framework."""
    universe: dict[str, set[str]] = {f: set() for f in FRAMEWORKS}
    for rule in rules:
        for fw, controls in rule.controls.items():
            universe[fw].update(controls)
    return universe


def coverage_by_db(findings: pd.DataFrame, inventory: pd.DataFrame,
                   rules: tuple[Rule, ...] = RULES) -> pd.DataFrame:
    """% de controles avaliados sem achado, por base e por framework."""
    universe = control_universe(rules)
    rows: list[dict] = []
    for _, db in inventory.iterrows():
        db_findings = findings[findings["db_id"] == db["db_id"]]
        row: dict = {"db_id": db["db_id"], "db_name": db["db_name"]}
        for fw in FRAMEWORKS:
            failed: set[str] = set()
            for controls in db_findings["controls"]:
                failed.update(controls.get(fw, ()))
            total = len(universe[fw])
            row[fw] = 100.0 * (1 - len(failed & universe[fw]) / total) if total else 100.0
        rows.append(row)
    return pd.DataFrame(rows)


def coverage_org(coverage: pd.DataFrame) -> dict[str, float]:
    """Cobertura média do perfil por framework."""
    return {fw: float(coverage[fw].mean()) for fw in FRAMEWORKS}
