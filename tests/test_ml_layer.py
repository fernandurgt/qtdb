"""Tests for SciPy / scikit-learn / pandas integration layer."""
import numpy as np
import polars as pl
import pytest

from qtdb.data.generate import generate_events
from qtdb.ml.anomaly import detect_anomalies, feature_matrix
from qtdb.ml.interop import pandas_to_polars, polars_to_pandas
from qtdb.ml.stats import fit_lognormal


def test_lognormal_fit_recovers_known_distribution():
    rng = np.random.default_rng(7)
    samples = rng.lognormal(mean=10.0, sigma=0.5, size=20000)
    fit = fit_lognormal(samples)
    assert fit["shape_sigma"] == pytest.approx(0.5, abs=0.03)
    assert fit["scale_eur"] == pytest.approx(np.exp(10.0), rel=0.03)
    assert fit["ks_statistic"] < 0.02
    lo, hi = fit["median_ci95_eur"]
    assert lo < fit["quantiles"]["p50"]["parametric_eur"] < hi


def test_lognormal_fit_rejects_tiny_sample():
    with pytest.raises(ValueError):
        fit_lognormal(np.array([1.0, 2.0, 3.0]))


def test_anomaly_detection_deterministic_and_flags_contamination():
    frame = generate_events(5000)
    a = detect_anomalies(frame)
    b = detect_anomalies(frame)
    assert a == b
    assert a["flagged"] == pytest.approx(50, abs=5)
    assert len(a["top_anomalies"]) == 10
    scores = [t["anomaly_score"] for t in a["top_anomalies"]]
    assert scores == sorted(scores, reverse=True)


def test_feature_matrix_shape():
    frame = generate_events(300)
    assert feature_matrix(frame).shape == (300, 8)


def test_pandas_round_trip_preserves_values():
    frame = generate_events(1000).select(
        ["event_id", "profile", "severity", "criticality", "records_exposed"]
    )
    pdf = polars_to_pandas(frame)
    assert list(pdf.columns) == frame.columns
    back = pandas_to_polars(pdf)
    assert back.height == frame.height
    assert back["event_id"].to_list() == frame["event_id"].to_list()
    assert back["records_exposed"].sum() == frame["records_exposed"].sum()
    assert isinstance(back, pl.DataFrame)


def test_lognormal_fit_reports_descriptive_ks_verdict():
    """A4 regression: fit is never sold as validated."""
    rng = np.random.default_rng(3)
    fit = fit_lognormal(rng.lognormal(mean=10.0, sigma=0.4, size=5000))
    assert "descriptive" in fit["ks_method"]
    assert "descriptive KS" in fit["ks_verdict"]
