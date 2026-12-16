"""SciPy distribution fitting for the FAIR Monte Carlo output.

The Monte Carlo produces an empirical annualised-loss distribution. Fitting
a parametric lognormal (the standard FAIR loss-magnitude family) gives a
closed form for tail quantiles beyond the simulated sample and a goodness-
of-fit check (Kolmogorov-Smirnov) that tells us whether the parametric
shortcut is defensible at all. All inputs are simulated; the fit describes
the model, not a real estate.
"""
from __future__ import annotations

import numpy as np
from scipy import stats


def fit_lognormal(samples: np.ndarray) -> dict:
    """Fit lognormal (loc fixed at 0) to positive loss samples.

    Returns shape/scale, KS statistic + p-value against the fitted CDF,
    and parametric vs empirical quantiles so callers can show both.
    """
    x = np.asarray(samples, dtype=float)
    x = x[np.isfinite(x) & (x > 0)]
    if x.size < 100:
        raise ValueError("need at least 100 positive samples to fit")
    shape, loc, scale = stats.lognorm.fit(x, floc=0)
    ks = stats.kstest(x, "lognorm", args=(shape, loc, scale))
    quantiles = {}
    for q in (0.10, 0.50, 0.90, 0.99):
        quantiles[f"p{int(q * 100)}"] = {
            "empirical_eur": round(float(np.quantile(x, q)), 2),
            "parametric_eur": round(
                float(stats.lognorm.ppf(q, shape, loc=loc, scale=scale)), 2
            ),
        }
    # 95% CI for the median via bootstrap-free normal approx on log scale:
    # log-median = log(scale); SE = shape/sqrt(n).
    half = 1.96 * shape / np.sqrt(x.size)
    median_ci = [
        round(float(scale * np.exp(-half)), 2),
        round(float(scale * np.exp(half)), 2),
    ]
    # KS caveat: parameters are estimated from the same sample, so the
    # classical KS p-value is descriptive only (a Lilliefors/bootstrap
    # correction would be needed for a formal test). We report the
    # verdict transparently instead of selling the fit as validated.
    rejected = float(ks.pvalue) < 0.05
    return {
        "family": "lognormal",
        "ks_method": "descriptive; parameters estimated from the same "
                     "sample, classical p-value not formally valid",
        "ks_verdict": (
            "lognormal rejected at 5% (descriptive KS) — use empirical "
            "quantiles; parametric tail is indicative only"
            if rejected else
            "lognormal not rejected at 5% (descriptive KS)"
        ),
        "samples": int(x.size),
        "shape_sigma": round(float(shape), 6),
        "scale_eur": round(float(scale), 2),
        "ks_statistic": round(float(ks.statistic), 6),
        "ks_pvalue": round(float(ks.pvalue), 6),
        "quantiles": quantiles,
        "median_ci95_eur": median_ci,
        "note": "Fit describes the simulated FAIR model output, not observed losses. "
                "KS is descriptive (parameters estimated from sample).",
    }
