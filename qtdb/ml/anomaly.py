"""scikit-learn anomaly detection over synthetic crypto-finding events.

IsolationForest (fixed seed, deterministic) over numeric risk features of
the simulated estate. Purpose: surface the small set of assets whose
combination of exposure is unusual — the review queue a CISO would look at
first. This is exploration over mock data; scores are relative rankings,
not probabilities of compromise.
"""
from __future__ import annotations

import numpy as np
import polars as pl
from sklearn.ensemble import IsolationForest

FEATURES = (
    "criticality",
    "records_exposed_log10",
    "retention_years_x",
    "migration_years_y",
    "key_size",
    "severity_weight",
    "tls_legacy",
    "pqc_ready",
)
_SEVERITY_W = {"critical": 4, "high": 3, "medium": 2, "low": 1}


def feature_matrix(frame: pl.DataFrame) -> np.ndarray:
    """Numeric feature matrix from a synthetic events frame (deterministic)."""
    sev = np.array([_SEVERITY_W[s] for s in frame["severity"].to_list()], dtype=float)
    return np.column_stack(
        [
            frame["criticality"].to_numpy().astype(float),
            np.log10(frame["records_exposed"].to_numpy().astype(float) + 1.0),
            frame["retention_years_x"].to_numpy().astype(float),
            frame["migration_years_y"].to_numpy().astype(float),
            frame["key_size"].to_numpy().astype(float),
            sev,
            np.array([1.0 if t in ("TLSv1.0", "TLSv1.1") else 0.0
                      for t in frame["tls_version"].to_list()]),
            np.array([1.0 if k.startswith("ML-") else 0.0
                      for k in frame["key_algorithm"].to_list()]),
        ]
    )


def detect_anomalies(frame: pl.DataFrame, seed: int = 20261216,
                     contamination: float = 0.01, top_n: int = 10) -> dict:
    """Fit IsolationForest and return the top anomalous simulated events."""
    if frame.height < 200:
        raise ValueError("need at least 200 events for anomaly detection")
    X = feature_matrix(frame)
    model = IsolationForest(
        n_estimators=200, contamination=contamination, random_state=seed, n_jobs=1
    )
    labels = model.fit_predict(X)
    scores = -model.score_samples(X)  # higher = more anomalous
    order = np.argsort(-scores)[:top_n]
    rows = frame.to_dicts()
    top = [
        {
            "event_id": int(rows[i]["event_id"]),
            "profile": rows[i]["profile"],
            "db_id": rows[i]["db_id"],
            "severity": rows[i]["severity"],
            "rule_id": rows[i]["rule_id"],
            "key_algorithm": rows[i]["key_algorithm"],
            "tls_version": rows[i]["tls_version"],
            "criticality": int(rows[i]["criticality"]),
            "records_exposed": int(rows[i]["records_exposed"]),
            "anomaly_score": round(float(scores[i]), 6),
        }
        for i in order
    ]
    return {
        "model": "IsolationForest(n_estimators=200)",
        "seed": seed,
        "features": list(FEATURES),
        "events_scored": int(frame.height),
        "contamination": contamination,
        "flagged": int((labels == -1).sum()),
        "top_anomalies": top,
        "note": "Exploration over simulated data; scores rank unusual "
                "combinations, they are not compromise probabilities.",
    }
