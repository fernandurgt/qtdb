"""qtdb Streamlit dashboard: Executive view (CEO/CFO) and Technical view (CISO/DBA).

Run from the project root:  streamlit run dashboard/app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from datasets.mock_enterprise_dbs import get_profile, list_profiles
from qtdb.core.compliance_map import coverage_by_db, coverage_org
from qtdb.core.pqc_analyzer import build_inventory, mosca_analysis, mosca_summary
from qtdb.core.risk_model import (investment_ranking, load_assumptions, percentiles,
                                  simulate_profile)
from qtdb.core.rules_engine import SEVERITY_ORDER, evaluate
from qtdb.exporters.cyclonedx_cbom import build_cbom, to_json

DISCLAIMER = "Simulated data. Estimates are decision models based on declared assumptions."
VIEW_EXEC = "Executive view (CEO/CFO)"
VIEW_TECH = "Technical view (CISO/DBA)"
SEV_COLORS = {"critical": "#b91c1c", "high": "#ea580c", "medium": "#ca8a04", "low": "#2563eb"}


def fmt_eur(value: float) -> str:
    """Format euros compactly."""
    if abs(value) >= 1e6:
        return f"€ {value / 1e6:,.2f} M"
    return f"€ {value / 1e3:,.0f}k"


@st.cache_data(show_spinner="Running analysis…")
def analyze(profile: str) -> dict:
    """Full pipeline for one profile (rules, Mosca, FAIR, compliance, CBOM)."""
    assumptions = load_assumptions()
    scenarios = assumptions["mosca_scenarios"]
    raw = get_profile(profile)
    inventory = build_inventory(raw)
    findings = evaluate(raw)
    mosca = mosca_analysis(inventory, scenarios)
    risk_now, total_now = simulate_profile(inventory, findings, profile, assumptions)
    risk_rem, total_rem = simulate_profile(inventory, findings, profile, assumptions, remediated=True)
    coverage = coverage_by_db(findings, inventory)
    cbom = build_cbom(inventory, profile)
    return {
        "scenarios": scenarios, "inventory": inventory, "findings": findings, "mosca": mosca,
        "risk_now": risk_now, "risk_rem": risk_rem, "total_now": total_now, "total_rem": total_rem,
        "coverage": coverage, "coverage_org": coverage_org(coverage),
        "ranking": investment_ranking(risk_now, risk_rem, findings),
        "cbom_json": to_json(cbom), "iterations": int(assumptions["simulation"]["iterations"]),
    }


def mosca_chart(mosca: pd.DataFrame, scenarios: dict) -> go.Figure:
    """X + Y per database against each scenario Z line."""
    d = mosca.sort_values("total_xy")
    fig = go.Figure()
    fig.add_bar(y=d["db_name"], x=d["retention_years_x"], name="X: secrecy lifetime (years)", orientation="h")
    fig.add_bar(y=d["db_name"], x=d["migration_years_y"], name="Y: migration time (years)", orientation="h")
    colors = ["#16a34a", "#ca8a04", "#b91c1c"]
    for i, (name, z) in enumerate(scenarios.items()):
        fig.add_vline(x=z, line_dash="dash", line_color=colors[i % 3],
                      annotation_text=f"Z {name} = {z}y", annotation_position="top")
    fig.update_layout(barmode="stack", height=380, xaxis_title="Years",
                      margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h", y=-0.2))
    return fig


def view_executive(res: dict) -> None:
    p, pr = percentiles(res["total_now"]), percentiles(res["total_rem"])
    at_risk = mosca_summary(res["mosca"], res["scenarios"])

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Annual loss expectancy P10", fmt_eur(p["p10"]))
    c2.metric("Annual loss expectancy P50", fmt_eur(p["p50"]))
    c3.metric("Annual loss expectancy P90 (stress)", fmt_eur(p["p90"]))
    c4.metric("P50 reduction after remediation", fmt_eur(p["p50"] - pr["p50"]),
              delta=f"-{(1 - pr['p50'] / p['p50']) * 100:.0f}%" if p["p50"] else None,
              delta_color="inverse")

    left, right = st.columns(2)
    with left:
        st.subheader("Annual loss expectancy distribution")
        fig = go.Figure(go.Histogram(x=res["total_now"] / 1e6, nbinsx=60, name="Today", opacity=0.75))
        fig.add_histogram(x=res["total_rem"] / 1e6, nbinsx=60, name="After remediation", opacity=0.6)
        for label, key in (("P10", "p10"), ("P50", "p50"), ("P90", "p90")):
            fig.add_vline(x=p[key] / 1e6, line_dash="dot", annotation_text=label)
        fig.update_layout(barmode="overlay", height=360, xaxis_title="Annual loss expectancy (M€)",
                          yaxis_title="Iterations", margin=dict(l=10, r=10, t=30, b=10),
                          legend=dict(orientation="h", y=-0.25))
        st.plotly_chart(fig, width="stretch")
        st.caption(f"Monte Carlo with {res['iterations']:,} iterations (FAIR: LEF × LM).")
    with right:
        st.subheader("Expected loss per database (P50, P10-P90 range)")
        r = res["risk_now"].sort_values("ale_p50", ascending=False)
        fig = go.Figure(go.Bar(
            x=r["db_name"], y=r["ale_p50"] / 1e6,
            error_y=dict(type="data", symmetric=False,
                         array=(r["ale_p90"] - r["ale_p50"]) / 1e6,
                         arrayminus=(r["ale_p50"] - r["ale_p10"]) / 1e6)))
        fig.update_layout(height=360, yaxis_title="M€ / year", margin=dict(l=10, r=10, t=30, b=10))
        st.plotly_chart(fig, width="stretch")

    st.subheader("Post-quantum readiness: assets at risk (Mosca theorem)")
    cols = st.columns(len(at_risk))
    total_dbs = len(res["inventory"])
    for col, (name, n) in zip(cols, at_risk.items()):
        col.metric(f"{name.capitalize()} scenario (Z = {res['scenarios'][name]} years)", f"{n} of {total_dbs}")
    st.plotly_chart(mosca_chart(res["mosca"], res["scenarios"]), width="stretch")

    left, right = st.columns(2)
    with left:
        st.subheader("Assessed control coverage")
        cov = pd.DataFrame({"Framework": list(res["coverage_org"]),
                            "Coverage (%)": list(res["coverage_org"].values())})
        fig = px.bar(cov, x="Framework", y="Coverage (%)", range_y=[0, 100], text_auto=".0f")
        fig.update_layout(height=320, margin=dict(l=10, r=10, t=30, b=10))
        st.plotly_chart(fig, width="stretch")
        st.caption("Counts only controls qtdb rules can verify; "
                   "it is not formal compliance.")
    with right:
        st.subheader("Investment priority")
        rk = res["ranking"].copy()
        table = pd.DataFrame({
            "Database": rk["db_name"],
            "P50 reduction / year": rk["reduction_p50"].map(fmt_eur),
            "Effort (days)": rk["effort_days_total"],
            "Reduction per day": rk["reduction_per_day"].map(fmt_eur),
        })
        st.dataframe(table, hide_index=True, width="stretch")
        st.caption("Ranked by P50 risk reduction per remediation effort day.")


def view_technical(res: dict) -> None:
    findings = res["findings"]

    st.subheader("Findings with evidence")
    if findings.empty:
        st.success("No findings for this profile.")
    else:
        sev = st.multiselect("Severity", list(SEVERITY_ORDER), default=list(SEVERITY_ORDER))
        view = findings[findings["severity"].isin(sev)]
        table = pd.DataFrame({
            "Database": view["db_name"], "Rule": view["rule_id"], "Finding": view["title"],
            "Severity": view["severity"], "Observed": view["observed_value"],
            "Controls": view["controls"].map(
                lambda c: "; ".join(f"{k}: {', '.join(v)}" for k, v in c.items())),
            "SHA-256 evidence": view["evidence_sha256"].str[:16] + "…",
            "UTC": view["timestamp_utc"],
        })
        st.dataframe(table, hide_index=True, width="stretch")

    st.subheader("Mosca timeline")
    st.plotly_chart(mosca_chart(res["mosca"], res["scenarios"]), width="stretch")
    scen = list(res["scenarios"])
    cols = ["db_name", "key_algorithm", "key_size", "pq_status", "retention_years_x",
            "migration_years_y", "total_xy"] + [f"at_risk_{s}" for s in scen]
    st.dataframe(res["mosca"][cols], hide_index=True, width="stretch")

    st.subheader("Remediation scripts")
    st.caption("Templates to adapt to your environment. Review and test in staging before applying.")
    for _, f in findings.iterrows():
        with st.expander(f"[{f['severity'].upper()}] {f['db_name']}: {f['title']}"):
            st.code(f["remediation_sql"], language="sql")
            st.caption(f"Rule {f['rule_id']} · {f['cis_ref']} · SHA-256 evidence {f['evidence_sha256']}")

    st.subheader("Cryptographic inventory (CBOM CycloneDX 1.6)")
    st.download_button("Download CBOM (JSON)", res["cbom_json"], file_name="qtdb_cbom.cdx.json",
                       mime="application/json")
    with st.expander("Preview JSON"):
        st.code(res["cbom_json"], language="json")


def main() -> None:
    st.set_page_config(page_title="qtdb", page_icon="🛡️", layout="wide")
    st.title("qtdb")
    st.caption("Data resilience, risk governance and post-quantum readiness")
    st.warning(DISCLAIMER)

    with st.sidebar:
        st.header("Settings")
        profile = st.selectbox("Enterprise profile", list_profiles())
        view = st.radio("View", [VIEW_EXEC, VIEW_TECH])

    res = analyze(profile)
    st.header(f"{profile}: {view}")
    if view == VIEW_EXEC:
        view_executive(res)
    else:
        view_technical(res)


main()
