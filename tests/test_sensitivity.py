"""SCORING.md item 37: the sensitivity analyses, validated before they touch MIMIC.

Hand-computed checks for S-P, S-W, the Nelson-Aalen hazard and Rubin's rules; recovery tests
on the synthetic generator for S-MI (missingness completely at random, and at random given
treatment and the outcome, where complete cases are biased) and for overlap weights (the
truth in the overlap population, from the potential outcomes weighted by e(1 - e))."""

import numpy as np
import pandas as pd
import pytest
from lifelines import CoxPHFitter

from agentic_tte.agents.statistician import analyze, sensitivity
from agentic_tte.protocol import TargetTrialProtocol, TreatmentStrategy
from agentic_tte.stats.sensitivity import (
    nelson_aalen,
    positivity,
    rubin,
    scheme_weights,
    weight_summary,
)
from agentic_tte.synth.dgp import Scenario, generate, propensity

P = TargetTrialProtocol(protocol_id="S", treatment_strategies=[
    TreatmentStrategy(label="T", description="t"),
    TreatmentStrategy(label="C", description="c", is_comparator=True)])  # fmt: skip
MI_TEST = {"m": 10, "iterations": 10}  # MIMIC uses the pre-registered 20 and 20


def test_positivity_by_hand():
    ps = np.array([0.2, 0.4, 0.9, 1.0, 0.05, 0.1, 0.3, 0.6])
    a = np.array([1, 1, 1, 1, 0, 0, 0, 0])
    p = positivity(ps, a)
    assert p.support == (0.2, 0.6)  # larger minimum, smaller maximum
    assert p.outside == {"treatment": 0.5, "comparator": 0.5}  # 0.9, 1.0 | 0.05, 0.1
    assert p.separated == 1  # the score of exactly 1
    assert p.legacy_extreme == pytest.approx(1 / 8)  # only 1.0 is outside 0.05-0.95
    assert p.quantiles["treatment"]["min"] == 0.2 and p.quantiles["comparator"]["max"] == 0.6


def test_weights_by_hand():
    ps = np.array([0.25, 0.5, 0.5, 0.75])
    a = np.array([1, 1, 0, 0])
    # stabilized ATE weights: P(A=a) / P(A=a | X); P(A=1) = 0.5
    assert scheme_weights(ps, a, "untruncated") == pytest.approx([2.0, 1.0, 1.0, 2.0])
    assert scheme_weights(ps, a, "overlap") == pytest.approx([0.75, 0.5, 0.5, 0.75])
    s = weight_summary(np.array([2.0, 1.0, 1.0, 2.0]), a)
    assert s["treatment"]["ess"] == pytest.approx(9 / 5)  # (2 + 1)^2 / (4 + 1)
    assert s["treatment"]["max"] == 2.0 and s["comparator"]["min"] == 1.0
    # per-arm truncation clips each arm at its own 1st and 99th percentiles
    rng = np.random.default_rng(1)
    ps = rng.uniform(0.01, 0.99, 400)
    a = (rng.random(400) < 0.5).astype(int)
    raw, cut = scheme_weights(ps, a, "untruncated"), scheme_weights(ps, a, "per_arm")
    for g in (a == 1, a == 0):
        lo, hi = np.quantile(raw[g], (0.01, 0.99))
        assert cut[g].min() == pytest.approx(lo) and cut[g].max() == pytest.approx(hi)
    # a propensity of exactly 1 for an untreated patient: an infinite weight, never hidden
    w = scheme_weights(np.array([0.5, 1.0]), np.array([1, 0]), "untruncated")
    assert np.isinf(w[1])


def test_nelson_aalen_and_rubin_by_hand():
    h = nelson_aalen(np.array([1.0, 2.0, 2.0, 3.0]), np.array([1, 1, 0, 1]))
    assert h == pytest.approx([1 / 4, 1 / 4 + 1 / 3, 1 / 4 + 1 / 3, 1 / 4 + 1 / 3 + 1])
    r = rubin([1.0, 2.0, 3.0], [1.0, 1.0, 1.0])
    assert r["estimate"] == 2.0 and r["within"] == 1.0 and r["between"] == 1.0
    assert r["se"] == pytest.approx(np.sqrt(1 + 4 / 3))
    assert r["df"] == pytest.approx(2 * (1 + 3 / 4) ** 2)  # (m - 1)(1 + 1/r)^2, r = 4/3
    assert 0 < r["fmi"] < 1
    none = rubin([0.5, 0.5], [0.04, 0.04])  # no between-imputation variance
    assert none["fmi"] == 0.0 and none["se"] == pytest.approx(0.2)


def _plant(c, seed: int, mar: bool) -> pd.DataFrame:
    f = c.frame.copy()
    rng = np.random.default_rng(seed)
    if mar:  # missing at random given treatment and the outcome
        pm = np.where((f.treated == 1) & (f.event == 1), 0.8, np.where(f.event == 1, 0.05, 0.3))
    else:
        pm = np.full(len(f), 0.3)
    f.loc[rng.random(len(f)) < pm, "lactate"] = np.nan
    return f


@pytest.mark.parametrize("mar", [True, False])
def test_s_mi_recovers_the_truth_where_complete_cases_fail(mar):
    c = generate(Scenario(n=3000, seed=11, confounding=1.5))
    f = _plant(c, 11, mar)
    truth = c.truth_in(f.person_id)
    cc = analyze(f, P, confounders=c.confounders, horizon_days=28.0).primary
    s = sensitivity(f, P, confounders=c.confounders, horizon_days=None, mi=MI_TEST)
    mi = s.imputation.analysis["estimates"][0]
    assert s.imputation.imputed == {"lactate": pytest.approx(f.lactate.isna().mean(), abs=1e-4)}
    assert mi["lower"] <= truth <= mi["upper"], (truth, mi)
    if mar:  # complete cases lose the treated who died: biased toward benefit
        assert not cc.lower <= truth <= cc.upper and cc.hr < 0.5 * truth


def test_s_mi_pools_risk_measures_and_skips_a_complete_frame():
    c = generate(Scenario(n=800, seed=4, missing_lactate=0.3))
    s = sensitivity(c.frame, P, confounders=c.confounders, horizon_days=28.0, sw_bootstrap=20,
                    mi={"m": 3, "iterations": 3, "n_bootstrap": 20})  # fmt: skip
    rm = s.imputation.analysis["risk_measures"]
    assert set(rm["ci"]) == {"rr", "or_", "rd"} and rm["ci"]["rd"][0] < rm["rd"] < rm["ci"]["rd"][1]
    assert set(s.imputation.fmi) == {"hr", "rr", "or_", "rd"}
    full = generate(Scenario(n=400, seed=4), with_truth=False)
    s = sensitivity(full.frame, P, confounders=full.confounders, horizon_days=None, mi=MI_TEST)
    assert s.imputation.analysis is None and "no confounder is missing" in s.imputation.note


def _weighted_truth(t1, t0, w, horizon):
    t = np.r_[t1, t0]
    d = pd.DataFrame({"time": np.minimum(t, horizon), "event": (t <= horizon).astype(int),
                      "arm": np.r_[np.ones(len(t1)), np.zeros(len(t0))], "w": np.r_[w, w]})
    fit = CoxPHFitter().fit(d, "time", "event", weights_col="w", robust=True)
    return float(np.exp(fit.params_["arm"]))


def test_overlap_weights_recover_the_truth_in_the_overlap_population():
    c = generate(Scenario(n=4000, seed=21, modifier_threshold=8, confounding=1.5))
    e = propensity(c.frame, c.scenario)
    ato = _weighted_truth(c.potential.t1.to_numpy(), c.potential.t0.to_numpy(), e * (1 - e),
                          c.scenario.horizon_days)  # fmt: skip
    s = sensitivity(c.frame, P, confounders=c.confounders, horizon_days=None,
                    mi={"m": 2, "iterations": 2})  # fmt: skip
    w = {x.scheme: x for x in s.weighting}
    est = w["overlap"].analysis["estimates"][0]
    assert w["overlap"].estimand == "ATO" and w["untruncated"].estimand == "ATE"
    assert est["lower"] <= ato <= est["upper"], (ato, est)


def test_separation_is_reported_not_estimated():
    rng = np.random.default_rng(3)
    n = 400
    x = rng.normal(0, 1, n)
    a = (x > 0).astype(int)  # x decides treatment: a propensity of 0 or 1
    f = pd.DataFrame({"person_id": np.arange(n), "treated": a, "treat_start": 0.0,
                      "time": rng.exponential(20, n).clip(max=28), "x": x})
    f["event"] = (f.time < 28).astype(int)
    s = sensitivity(f, P, confounders=["x"], horizon_days=None, mi=MI_TEST)
    assert s.positivity.separated > 0
    un = next(w for w in s.weighting if w.scheme == "untruncated")
    if un.analysis is None:
        assert "infinite weights" in un.note
    md = s.to_markdown()  # the report shows diagnostics only, never an estimate
    assert "S-P positivity" in md and "S-W weighting" in md
    for w in s.weighting:
        if w.analysis:
            assert f"{w.analysis['estimates'][0]['hr']:.3f}" not in md
