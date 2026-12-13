"""SCORING item 39, statistician-v2: B3 (Crump trimming) and B4 (bias diagnostics), checked
against hand values and the synthetic generator before they touch MIMIC. v1 must not change."""

import numpy as np
import pandas as pd
import pytest

from agentic_tte.agents.statistician import analyze
from agentic_tte.protocol import TargetTrialProtocol, TreatmentStrategy
from agentic_tte.protocol.models import Duration
from agentic_tte.stats import CRUMP, crump_keep, evalue_rr, propensity_scores
from agentic_tte.synth.dgp import Scenario, generate

P = TargetTrialProtocol(protocol_id="S", treatment_strategies=[
    TreatmentStrategy(label="T", description="t"),
    TreatmentStrategy(label="C", description="c", is_comparator=True)])  # fmt: skip


def test_crump_and_evalue_rr_by_hand():
    ps = pd.Series([0.05, 0.1, 0.5, 0.9, 0.95])
    assert crump_keep(ps).tolist() == [False, True, True, True, False]  # bounds inclusive
    assert CRUMP == (0.1, 0.9)
    e = evalue_rr(2.0, 1.5, 2.5)
    assert e["evalue"] == pytest.approx(2 + np.sqrt(2))  # RR + sqrt(RR (RR - 1))
    assert e["evalue_ci"] == pytest.approx(1.5 + np.sqrt(1.5 * 0.5))  # the limit nearest 1
    assert evalue_rr(0.5, 0.3, 1.2)["evalue_ci"] == 1.0  # the CI covers 1
    assert evalue_rr(0.5)["evalue"] == pytest.approx(2 + np.sqrt(2))  # 1/RR for RR < 1


def test_v1_is_unchanged_and_v2_is_opt_in():
    c = generate(Scenario(n=1500, seed=5, confounding=1.5))
    a = analyze(c.frame, P, confounders=c.confounders, horizon_days=28.0)
    b = analyze(c.frame, P, confounders=c.confounders, horizon_days=28.0, version="v1")
    assert a.model_dump() == b.model_dump()
    assert a.version == "v1" and not a.trimmed and a.residual_imbalance is None
    with pytest.raises(ValueError):
        analyze(c.frame, P, confounders=c.confounders, version="v3")


def test_v2_trims_and_covers_the_truth_in_the_trimmed_population():
    c = generate(Scenario(n=4000, seed=21, confounding=1.5))
    f = c.frame
    keep = crump_keep(propensity_scores(f, c.confounders, "treated"))
    assert 0 < (~keep).sum() < len(f)  # strong confounding: some patients are trimmed
    truth = c.truth_in(f.person_id[keep])  # the marginal effect in the trimmed population
    r = analyze(f, P, confounders=c.confounders, horizon_days=28.0, version="v2")
    assert r.version == "v2" and r.n_analysed == int(keep.sum())
    assert set(r.trimmed) == {"treatment", "comparator"}
    p = r.primary
    assert p.lower <= truth <= p.upper, (truth, p)
    assert isinstance(r.residual_imbalance, bool) and r.max_smd_after is not None
    md = r.to_markdown()
    assert "Crump trimming" in md and "Bias diagnostics (v2)" in md


def test_v2_adds_the_risk_ratio_evalue():
    c = generate(Scenario(n=800, seed=4))
    r = analyze(c.frame, P, confounders=c.confounders, horizon_days=28.0, n_bootstrap=20,
                version="v2")  # fmt: skip
    rm = r.risk_measures
    assert rm and rm["rr"] and rm["ci"]["rr"], r.notes
    assert "rr_evalue" in r.evalue and "rr_evalue_ci" in r.evalue


# --- B1: time-varying clone-censor weights -----------------------------------------------------

COV = ["age", "sofa", "lactate"]


def _risks(f, tv=None, **kw):
    from agentic_tte.stats.bootstrap import _km_entry
    from agentic_tte.stats.ccw import clone_censor_weight

    tvc = ["sofa"] if tv is not None else None
    long = clone_censor_weight(f, grace=3, covariates=COV, interval=1.0, tv=tv, tv_covariates=tvc,
                               **kw)  # fmt: skip
    return _km_entry(long[long.arm == 1], 28.0), _km_entry(long[long.arm == 0], 28.0)


@pytest.mark.parametrize("seed", [10, 12])
def test_b1_recovers_the_truth_where_baseline_weights_are_biased(seed):
    """Deterioration during the grace period drives both starting treatment and death. Baseline
    weights (v1) cannot see it and are biased toward harm; v2 recovers the true risks."""
    from agentic_tte.stats.ccw import ccw_hr
    from agentic_tte.synth.dgp import Deterioration, generate_deterioration

    c, tv = generate_deterioration(Deterioration(seed=seed, n=30_000))
    f, p = c.frame, c.potential
    t1, t0 = (p.t1_last <= 28).mean(), (p.t0 <= 28).mean()
    v1 = _risks(f)
    v2 = _risks(f, tv, sequential=True)
    assert abs((v1[0] - v1[1]) - (t1 - t0)) > 0.08  # v1: the benefit mostly disappears
    assert abs(v2[0] - t1) < 0.02 and abs(v2[1] - t0) < 0.025
    assert abs((v2[0] - v2[1]) - (t1 - t0)) < 0.025
    truth = c.truth_in(f.person_id, "t1_last")
    hr1 = ccw_hr(f, grace=3, covariates=COV, interval=1.0)
    hr2 = ccw_hr(f, grace=3, covariates=COV, interval=1.0, tv=tv, tv_covariates=["sofa"],
                 sequential=True)  # fmt: skip
    assert np.log(hr1.hr / truth) > 0.25  # toward harm
    assert abs(np.log(hr2.hr / truth)) < 0.1


def test_b1_needs_v2_and_resamples_tv_with_patients():
    from agentic_tte.stats.bootstrap import _resample_tv
    from agentic_tte.synth.dgp import Deterioration, generate_deterioration

    tv = pd.DataFrame({"person_id": [1, 1, 2], "time": [0.0, 1.0, 0.0], "sofa": [5, 9, 3]})
    b = _resample_tv(tv, np.array([1, 1, 3, 2]), np.array([0, 1, 2, 3]))
    assert b.person_id.tolist() == [0, 0, 1, 1, 3] and b.sofa.tolist() == [5, 9, 5, 9, 3]
    c, days = generate_deterioration(Deterioration(n=1500, seed=3))
    proto = P.model_copy(deep=True)
    proto.treatment_strategies[0].grace_period = Duration(amount=3, unit="day")
    with pytest.raises(ValueError):
        analyze(c.frame, proto, confounders=COV, tv=days, tv_covariates=["sofa"])
    r = analyze(c.frame, proto, confounders=COV, horizon_days=28.0, n_bootstrap=5,
                version="v2", tv=days, tv_covariates=["sofa"])  # fmt: skip
    assert r.primary_method == "clone-censor-weight"
    assert any("updated during the grace period with: sofa" in n for n in r.notes)
    assert r.risk_measures and r.risk_measures["n_bootstrap"] == 5
