"""SCORING item 39, statistician-v2: B3 (Crump trimming) and B4 (bias diagnostics), checked
against hand values and the synthetic generator before they touch MIMIC. v1 must not change."""

import numpy as np
import pandas as pd
import pytest

from agentic_tte.agents.statistician import analyze
from agentic_tte.protocol import TargetTrialProtocol, TreatmentStrategy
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
