"""Generate a deterministic JSON snapshot of the qtdb analysis for the frontend.

The snapshot is built exclusively from the simulated mock profiles and the
declared assumptions in datasets/assumptions.yaml. A fixed timestamp and the
fixed Monte Carlo seed in the assumptions make the output byte-for-byte
reproducible: running this script twice produces the same file.

Usage (from the repository root):
    python scripts/generate_snapshot.py [--output frontend/public/snapshot.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from datasets.mock_enterprise_dbs import (  # noqa: E402
    LABEL,
    get_profile,
    list_profiles,
    profile_slug,
)
from qtdb import __version__  # noqa: E402
from qtdb.core.compliance_map import (  # noqa: E402
    control_universe,
    coverage_by_db,
    coverage_org,
)
from qtdb.core.pqc_analyzer import build_inventory, mosca_analysis, mosca_summary  # noqa: E402
from qtdb.core.risk_model import (  # noqa: E402
    investment_ranking,
    load_assumptions,
    percentiles,
    simulate_profile,
)
from qtdb.core.rules_engine import RULE_VERSION, evaluate  # noqa: E402
from qtdb.data.generate import generate_events  # noqa: E402
from qtdb.exporters.cyclonedx_cbom import build_cbom  # noqa: E402
from qtdb.ml.anomaly import detect_anomalies  # noqa: E402
from qtdb.ml.stats import fit_lognormal  # noqa: E402

# Fixed timestamp: the snapshot is a reproducible artefact of declared
# assumptions, not a live measurement.
SNAPSHOT_TIMESTAMP = "2026-12-16T00:00:00+00:00"
DISCLAIMER = (
    "Simulated data. Estimates are decision models based on declared "
    "assumptions (datasets/assumptions.yaml), not predictions, measurements "
    "of a real estate, or formal compliance assessments."
)
HISTOGRAM_BINS = 40


def _records(df) -> list[dict]:
    """DataFrame -> JSON-safe records (numpy scalars converted)."""
    out: list[dict] = []
    for row in df.to_dict(orient="records"):
        out.append({k: _jsonable(v) for k, v in row.items()})
    return out


def _jsonable(value):
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return round(float(value), 2)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, float):
        return round(value, 2)
    if isinstance(value, dict):
        return {k: list(v) if isinstance(v, tuple) else v for k, v in value.items()}
    return value


def _histogram(samples: np.ndarray, edges: np.ndarray) -> list[int]:
    counts, _ = np.histogram(samples, bins=edges)
    return [int(c) for c in counts]


def analyze_profile(profile: str, assumptions: dict) -> dict:
    """Run the full core pipeline for one simulated profile."""
    scenarios = assumptions["mosca_scenarios"]
    raw = get_profile(profile)
    inventory = build_inventory(raw)
    findings = evaluate(raw, timestamp=SNAPSHOT_TIMESTAMP)
    mosca = mosca_analysis(inventory, scenarios)
    risk_now, total_now = simulate_profile(inventory, findings, profile, assumptions)
    risk_rem, total_rem = simulate_profile(
        inventory, findings, profile, assumptions, remediated=True
    )
    coverage = coverage_by_db(findings, inventory)
    ranking = investment_ranking(risk_now, risk_rem, findings)
    # Enrich ranking so a zero-effort database reads correctly in the UI:
    # no hardening finding != no risk and != no PQC migration.
    inv_by_id = {r["db_id"]: r for r in _records(inventory)}
    mosca_by_id = {r["db_id"]: r for r in _records(mosca)}
    ranking_records = []
    for rec in _records(ranking):
        inv = inv_by_id[rec["db_id"]]
        rec["residual_ale_p50"] = rec["ale_p50"]
        rec["has_hardening_findings"] = rec["effort_days_total"] > 0
        rec["pq_status"] = inv["pq_status"]
        rec["mosca_at_risk_conservative"] = bool(
            mosca_by_id[rec["db_id"]].get("at_risk_conservative", False))
        ranking_records.append(rec)

    edges = np.linspace(0.0, float(np.percentile(total_now, 99.5)), HISTOGRAM_BINS + 1)
    severity_counts = (
        findings["severity"].value_counts().to_dict() if not findings.empty else {}
    )

    return {
        # slug = stable API/URL identifier; name = display text only.
        "slug": profile_slug(profile),
        "name": profile,
        "data_label": LABEL,
        "databases": int(len(inventory)),
        "inventory": _records(inventory),
        "mosca": {
            "scenarios_years": {k: float(v) for k, v in scenarios.items()},
            "at_risk": mosca_summary(mosca, scenarios),
            "assets": _records(mosca),
        },
        "findings": _records(findings),
        "severity_counts": {k: int(severity_counts.get(k, 0))
                            for k in ("critical", "high", "medium", "low")},
        "risk": {
            "iterations": int(assumptions["simulation"]["iterations"]),
            "seed": int(assumptions["simulation"]["seed"]),
            "total_now": {k: round(v, 2) for k, v in percentiles(total_now).items()},
            "total_remediated": {k: round(v, 2) for k, v in percentiles(total_rem).items()},
            "per_database": _records(risk_now),
            "histogram": {
                "edges_eur": [round(float(e), 2) for e in edges],
                "counts_now": _histogram(total_now, edges),
                "counts_remediated": _histogram(total_rem, edges),
                # Axis is truncated at P99.5 for readability; the tail
                # beyond it is counted, never silently dropped.
                "axis_truncated_at_percentile": 99.5,
                "overflow_now": int((total_now > edges[-1]).sum()),
                "overflow_remediated": int((total_rem > edges[-1]).sum()),
                "note": "Axis truncated at P99.5; overflow counts the "
                        "iterations above the axis.",
            },
        },
        "investment_ranking": ranking_records,
        "coverage": {
            "organisation_pct": {k: round(v, 1) for k, v in coverage_org(coverage).items()},
            "per_database": _records(coverage),
            # Denominators are tiny by design (only verifiable controls);
            # the UI must show them next to every percentage.
            "verifiable_controls": {k: len(v) for k, v in control_universe().items()},
            "note": "Coverage counts only the controls qtdb rules can verify; "
                    "it is not formal compliance.",
            "dora_applicability": (
                "DORA applies to financial entities; this profile is in scope."
                if profile_slug(profile) == "finance" else
                "DORA applies to financial entities; for this profile the "
                "DORA mapping is indicative only, not an applicability claim."
            ),
        },
        "cbom": build_cbom(inventory, profile, timestamp=SNAPSHOT_TIMESTAMP),
        "loss_distribution_fit": fit_lognormal(total_now),
    }


def _data_engineering() -> dict | None:
    """Measured benchmark metrics, embedded verbatim from benchmark.json.

    Timings are measurements from the machine that ran the benchmark, so
    they live in their own committed artefact; the snapshot stays
    deterministic because it embeds that file unchanged.
    """
    path = ROOT / "benchmark.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def build_snapshot(assumptions: dict | None = None) -> dict:
    assumptions = assumptions or load_assumptions()
    return {
        "qtdb_version": __version__,
        "rule_version": RULE_VERSION,
        "generated_at": SNAPSHOT_TIMESTAMP,
        "data_label": LABEL,
        "disclaimer": DISCLAIMER,
        "assumptions": {
            "simulation": assumptions["simulation"],
            "vulnerability": assumptions["vulnerability"],
            "mosca_scenarios_years": assumptions["mosca_scenarios"],
            "regulatory_caps": assumptions["regulatory_caps"],
            "source": "datasets/assumptions.yaml",
        },
        "profiles": [analyze_profile(name, assumptions) for name in list_profiles()],
        "data_engineering": _data_engineering(),
        "ml_stats": {
            "anomaly_detection": detect_anomalies(generate_events(20000)),
            "note": "SciPy lognormal fit per profile (loss_distribution_fit) "
                    "and scikit-learn IsolationForest over 20,000 simulated "
                    "events. Exploration over mock data, fixed seeds.",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default=str(ROOT / "frontend" / "public" / "snapshot.json"),
        help="Where to write the snapshot JSON.",
    )
    args = parser.parse_args()
    snapshot = build_snapshot()
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(snapshot, indent=2, ensure_ascii=False, sort_keys=False) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {output} ({output.stat().st_size:,} bytes, "
          f"{len(snapshot['profiles'])} simulated profiles)")


if __name__ == "__main__":
    main()
