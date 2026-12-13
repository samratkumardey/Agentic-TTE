"""Statistician: analysis frame + protocol -> effect estimates and diagnostics (PLAN.md §3).

Deterministic: the method comes from the protocol's analysis plan through a fixed menu, and
every number from ``agentic_tte.stats``. An LLM may later choose among the menu's options; it
never computes a number (PLAN.md §1).

Menu:
- primary: clone-censor-weight when the treatment strategy has a grace period (or the plan
  asks for it), otherwise IPTW (stabilized ATE weights, marginal Cox with robust SEs), or
  propensity-score matching when the plan says ``psm`` (an ATT, with pair-clustered SEs);
- always: the crude Cox HR, IPTW as a secondary estimate, covariate balance (SMD before and
  after weighting), the proportional-hazards test, IPTW-weighted Kaplan-Meier risks at the
  horizon and the E-value of the primary estimate;
- with ``n_bootstrap`` (eval/SCORING.md R4: 500): risks under each strategy at the horizon, by
  the primary method's weighting (clone-censor-weight or IPTW), with the RR, OR and RD and
  bootstrap CIs that refit the weights (``agentic_tte.stats.bootstrap``).

Runs where the data are; only aggregates come out. Patients with a missing confounder are left
out (complete case), and the number is reported. No estimate is made when an arm has fewer than
11 patients or there are fewer than 11 events.
"""

from __future__ import annotations

import pandas as pd
from pydantic import BaseModel, Field

from agentic_tte.omop.gate import SMALL_CELL, suppress
from agentic_tte.protocol.models import TargetTrialProtocol
from agentic_tte.stats import (
    CRUMP,
    SMD_THRESHOLD,
    ccw_hr,
    cox_hr,
    crump_keep,
    evalue_hr,
    evalue_rr,
    iptw_weights,
    match_nearest,
    ph_test,
    propensity_scores,
    risk_difference,
    risk_measures,
    smd,
)

_DAYS = {"minute": 1 / 1440, "hour": 1 / 24, "day": 1, "week": 7, "month": 30.44, "year": 365.25}


class Estimate(BaseModel):
    method: str
    hr: float
    lower: float
    upper: float
    p: float
    n: int
    events: int


class AnalysisResult(BaseModel):
    primary_method: str | None = None
    estimates: list[Estimate] = Field(default_factory=list)
    n_frame: int
    n_analysed: int
    dropped_missing: int
    confounders: list[str]
    arms: dict[str, dict] = Field(default_factory=dict)  # suppressed counts
    smd_before: dict[str, float] = Field(default_factory=dict)
    smd_after: dict[str, float] = Field(default_factory=dict)
    risks: dict[str, float] = Field(default_factory=dict)
    risk_measures: dict | None = None  # RiskMeasures with bootstrap CIs (R4)
    ph_p: float | None = None
    evalue: dict[str, float] = Field(default_factory=dict)
    horizon_days: float | None = None
    immortal_time_risk: bool = False
    notes: list[str] = Field(default_factory=list)
    # statistician-v2 (SCORING item 39); left at their defaults by v1
    version: str = "v1"
    trimmed: dict[str, int | str] = Field(default_factory=dict)  # B3: removed per arm
    max_smd_after: float | None = None  # B4
    residual_imbalance: bool | None = None  # B4: a weighted SMD at or above the threshold

    @property
    def primary(self) -> Estimate | None:
        return next((e for e in self.estimates if e.method == self.primary_method), None)

    def to_markdown(self) -> str:
        lines = ["## Effect estimates", ""]
        if not self.estimates:
            lines += ["No estimate: " + "; ".join(self.notes), ""]
            return "\n".join(lines)
        lines += ["| Method | HR | 95% CI | p | N | Events |", "|---|---|---|---|---|---|"]
        for e in self.estimates:
            star = " (primary)" if e.method == self.primary_method else ""
            lines.append(f"| {e.method}{star} | {e.hr:.3f} | {e.lower:.3f}–{e.upper:.3f} | "
                         f"{e.p:.3g} | {suppress(e.n)} | {suppress(e.events)} |")  # fmt: skip
        lines.append("")
        if self.risks:
            lines.append(f"IPTW-weighted Kaplan-Meier risk at {self.horizon_days:g} days: "
                         f"treated {100 * self.risks['risk_treated']:.1f}%, untreated "
                         f"{100 * self.risks['risk_untreated']:.1f}% (difference "
                         f"{100 * self.risks['risk_difference']:+.1f} points).")
        if self.smd_after:
            worst = max(self.smd_after.values())
            lines.append(f"Balance: max SMD {max(self.smd_before.values()):.3f} before, "
                         f"{worst:.3f} after weighting "
                         f"({'balanced' if worst < SMD_THRESHOLD else 'IMBALANCED'}; "
                         f"threshold {SMD_THRESHOLD}).")
        rm = self.risk_measures
        if rm:
            ci = rm.get("ci") or {}

            def fmt(k, v, scale=1.0, sign=""):
                lo_hi = ci.get(k)
                c = f" ({scale * lo_hi[0]:{sign}.3f} to {scale * lo_hi[1]:{sign}.3f})" if lo_hi \
                    else " (no CI)"  # fmt: skip
                return f"{scale * v:{sign}.3f}{c}" if v is not None else "undefined"
            lines.append(f"Risks at {rm['horizon_days']:g} days ({rm['method']} weighting): "
                         f"treatment {100 * rm['risk_treated']:.1f}%, comparator "
                         f"{100 * rm['risk_untreated']:.1f}%. RR {fmt('rr', rm['rr'])}; "
                         f"OR {fmt('or_', rm['or_'])}; RD {fmt('rd', rm['rd'], 100, '+')} "
                         f"points; 95% percentile bootstrap, {rm['n_bootstrap']} resamples "
                         f"(seed {rm['seed']}), {rm['failed']} dropped.")  # fmt: skip
        if self.ph_p is not None:
            lines.append(f"Proportional hazards test (crude model): p = {self.ph_p:.3g}.")
        if self.evalue:
            ci = f", CI limit {self.evalue['evalue_ci']:.2f}" if "evalue_ci" in self.evalue else ""
            lines.append(f"E-value of the primary estimate: {self.evalue['evalue']:.2f}{ci}.")
        if self.trimmed:
            lines.append(f"Crump trimming (propensity {CRUMP[0]:g} to {CRUMP[1]:g}): removed "
                         f"{self.trimmed['treatment']} treated and {self.trimmed['comparator']} "
                         "comparator patients; the estimand is the effect in the remaining "
                         "population.")  # fmt: skip
        if self.residual_imbalance is not None:
            lines.append(f"Bias diagnostics (v2): largest weighted SMD {self.max_smd_after:.3f}"
                         + (" (RESIDUAL IMBALANCE)" if self.residual_imbalance else "") + ".")
        lines.append(f"Analysed {suppress(self.n_analysed)} of {suppress(self.n_frame)} "
                     f"({suppress(self.dropped_missing)} left out for a missing confounder).")
        lines += [""] + [f"- {n}" for n in self.notes]
        return "\n".join(lines) + "\n"


def _est(hr, method: str) -> Estimate:
    return Estimate(method=method, hr=hr.hr, lower=hr.lower, upper=hr.upper, p=hr.p, n=hr.n,
                    events=hr.events)  # fmt: skip


def _grace_days(protocol: TargetTrialProtocol) -> float | None:
    arm = next((a for a in protocol.treatment_strategies if not a.is_comparator), None)
    grace = arm.grace_period if arm else None
    return grace.amount * _DAYS[grace.unit] if grace else None


def analyze(frame: pd.DataFrame, protocol: TargetTrialProtocol, *, confounders: list[str],
            horizon_days: float | None = None, n_bootstrap: int = 0,
            active_comparator: bool = False, version: str = "v1",
            tv: pd.DataFrame | None = None,
            tv_covariates: list[str] | None = None) -> AnalysisResult:  # fmt: skip
    """Estimate the treatment effect in an analysis frame (``treated``, ``treat_start``,
    ``time``, ``event`` and the confounder columns). ``active_comparator``: the frame follows
    each patient from the strategy started first (``CompiledCohort.design``), so there is no
    time between time zero and initiation to handle and clone-censor-weight does not apply.

    ``version="v2"`` (SCORING item 39, statistician-v2): B3 removes patients whose propensity
    score lies outside ``CRUMP`` before any estimate, and B4 records the largest weighted SMD
    and a residual-imbalance label, plus the E-value of the risk ratio. B1: clone-censor-weight
    uses the sequential discrete-time weights and, when ``tv`` (severity measured during the
    grace period, ``person_id``, ``time`` and ``tv_covariates``) is given, a censoring model that
    updates with it. v1 is unchanged."""
    if version not in ("v1", "v2"):
        raise ValueError(f"unknown statistician version {version!r}")
    if tv is not None and version != "v2":
        raise ValueError("time-varying weights are statistician-v2 (SCORING item 39, B1)")
    ccw_opts: dict = {}
    if version == "v2":
        ccw_opts["sequential"] = True
        if tv is not None and tv_covariates:
            ccw_opts.update(tv=tv, tv_covariates=tv_covariates)
    d = frame.dropna(subset=confounders).reset_index(drop=True)
    n_cc = len(d)
    trimmed: dict[str, int | str] = {}
    if version == "v2" and confounders and d.treated.nunique() == 2:
        keep = crump_keep(propensity_scores(d, confounders, "treated"))
        gone = d[~keep]
        trimmed = {"treatment": suppress(int(gone.treated.sum())),
                   "comparator": suppress(int((1 - gone.treated).sum()))}  # fmt: skip
        d = d[keep].reset_index(drop=True)
    res = AnalysisResult(n_frame=len(frame), n_analysed=len(d),
                         dropped_missing=len(frame) - n_cc, confounders=confounders,
                         horizon_days=horizon_days, version=version,
                         trimmed=trimmed)  # fmt: skip
    for label, g in (("treatment", d[d.treated == 1]), ("comparator", d[d.treated == 0])):
        res.arms[label] = {"patients": suppress(len(g)), "events": suppress(int(g.event.sum()))}
    n1, n0 = int(d.treated.sum()), int((1 - d.treated).sum())
    if min(n1, n0) < SMALL_CELL or d.event.sum() < SMALL_CELL:
        res.notes.append(f"fewer than {SMALL_CELL} patients in an arm or events in total")
        return res
    if not confounders:
        res.notes.append("no confounders: estimates are unadjusted")

    grace_days = _grace_days(protocol)
    plan = protocol.analysis_plan
    if active_comparator:
        primary = "psm" if protocol.assignment.method == "psm" else "iptw"
        res.notes.append("active comparator: each patient is followed from the strategy "
                         f"started first; {primary.upper()} is the primary method "
                         "(clone-censor-weight is for initiation vs no initiation)")
    elif plan.immortal_time_handling == "clone_censor_weight" or (
            plan.immortal_time_handling == "auto" and grace_days):  # fmt: skip
        primary = "clone-censor-weight"
    elif protocol.assignment.method == "psm":
        primary = "psm"
    else:
        primary = "iptw"
        if protocol.assignment.method == "overlap_weights":
            res.notes.append("overlap weights are not implemented yet: IPTW used instead")
    res.primary_method = primary
    if primary != "clone-censor-weight":
        late = (d.treated == 1) & (d.treat_start.fillna(0) > 1e-6)
        share = late.sum() / max(n1, 1)
        if share > 0.05:
            res.immortal_time_risk = True
            res.notes.append(
                f"IMMORTAL-TIME RISK: treatment starts after time zero for {100 * share:.0f}% "
                "of the treated, and the protocol has no grace period, so the treated were "
                "classified by future exposure. Set a grace period (design review) to use "
                "clone-censor-weight; the estimates below are biased toward benefit.")

    res.estimates.append(_est(cox_hr(d), "crude"))
    if confounders:
        ps = propensity_scores(d, confounders, "treated")
        d["iptw"] = iptw_weights(ps, d["treated"])
        res.estimates.append(_est(cox_hr(d, weights="iptw"), "iptw"))
        res.smd_before = smd(d, confounders, "treated").round(4).to_dict()
        res.smd_after = smd(d, confounders, "treated", weights=d["iptw"]).round(4).to_dict()
        if horizon_days:
            res.risks = risk_difference(d, horizon_days, weights="iptw")
        if primary == "psm":
            m = match_nearest(d, ps, "treated")
            res.estimates.append(_est(cox_hr(m.data, cluster="pair_id"), "psm"))
            res.notes.append(f"PSM matched {m.n_matched_treated} of {m.n_treated} treated "
                             "(estimates the ATT)")
    elif primary in ("iptw", "psm"):
        res.primary_method = "crude"
    if primary == "clone-censor-weight":
        if confounders:
            res.estimates.append(_est(ccw_hr(d, grace=grace_days, covariates=confounders,
                                             **ccw_opts), "clone-censor-weight"))  # fmt: skip
            res.notes.append(f"clone-censor-weight with a {grace_days:g}-day grace period "
                             "(initiation within grace vs never)")
            if ccw_opts:
                tvs = ", ".join(ccw_opts.get("tv_covariates") or []) or "none supplied"
                res.notes.append("clone-censor-weight v2 (B1): sequential weights; censoring "
                                 f"model updated during the grace period with: {tvs}")
        else:
            res.primary_method = "crude"
            res.notes.append("clone-censor-weight needs confounders: crude estimate is primary")
    try:
        res.ph_p = ph_test(d)
    except Exception as e:  # noqa: BLE001 - a diagnostic, never fatal
        res.notes.append(f"PH test failed: {e}")
    p = res.primary
    res.evalue = evalue_hr(p.hr, p.lower, p.upper)
    if n_bootstrap and horizon_days and confounders:
        method = "ccw" if res.primary_method == "clone-censor-weight" else "iptw"
        if res.primary_method == "psm":
            res.notes.append("risk measures use IPTW weighting (the PSM estimand is the ATT)")
        try:
            res.risk_measures = risk_measures(
                d, horizon_days, method=method, covariates=confounders, grace=grace_days,
                n_bootstrap=n_bootstrap,
                **(ccw_opts if method == "ccw" else {})).model_dump(mode="json")  # fmt: skip
        except Exception as e:  # noqa: BLE001 - reported; the HR results stand
            res.notes.append(f"risk measures failed: {e}")
    if res.smd_after and max(res.smd_after.values()) >= SMD_THRESHOLD:
        res.notes.append("residual imbalance after weighting: interpret with caution")
    if version == "v2":
        if res.smd_after:
            res.max_smd_after = float(max(res.smd_after.values()))
            res.residual_imbalance = res.max_smd_after >= SMD_THRESHOLD
        rm = res.risk_measures or {}
        lohi = (rm.get("ci") or {}).get("rr")
        if rm.get("rr") and lohi:
            res.evalue.update({f"rr_{k}": v for k, v in evalue_rr(rm["rr"], *lohi).items()})
        if trimmed:
            res.notes.append(f"Crump trimming (B3): the estimand is the effect among patients "
                             f"with a propensity score from {CRUMP[0]:g} to {CRUMP[1]:g}")
    return res


MISSING_FLAG = 0.3  # a confounder missing for this share of the frame is flagged
PS_EXTREME = (0.05, 0.95)  # propensity scores outside this range count as near-violations


class BalanceReport(BaseModel):
    """Covariate balance from treatment and confounders only: no outcome, time or estimate
    goes in, so acting on it cannot be steered by the result (the design stage)."""

    n_frame: int
    n_complete: int
    confounders: list[str]
    missing: dict[str, float] = Field(default_factory=dict)  # share of the frame
    smd_before: dict[str, float] = Field(default_factory=dict)
    smd_after: dict[str, float] = Field(default_factory=dict)  # stabilized IPTW
    ps_extreme: float | None = None  # share of the complete cases outside PS_EXTREME
    max_weight: float | None = None
    flagged: dict[str, list[str]] = Field(default_factory=dict)  # column -> reasons
    notes: list[str] = Field(default_factory=list)

    def to_markdown(self) -> str:
        lines = ["## Covariate balance (before any outcome analysis)", "",
                 f"From treatment and confounders only (no outcomes). Complete cases "
                 f"{suppress(self.n_complete)} of {suppress(self.n_frame)}; flags: SMD after "
                 f"weighting ≥ {SMD_THRESHOLD}, or missing for ≥ {100 * MISSING_FLAG:.0f}%."]
        if self.confounders and self.smd_after:
            lines += ["", "| Confounder column | Missing | SMD before | SMD after | Flag |",
                      "|---|---|---|---|---|"]
            lines += [f"| {c} | {100 * self.missing.get(c, 0):.0f}% | "
                      f"{self.smd_before.get(c, float('nan')):.3f} | "
                      f"{self.smd_after.get(c, float('nan')):.3f} | "
                      f"{'; '.join(self.flagged.get(c, [])) or '–'} |" for c in self.confounders]
        if self.ps_extreme is not None:
            lines += ["", f"Propensity scores outside {PS_EXTREME[0]}–{PS_EXTREME[1]}: "
                          f"{100 * self.ps_extreme:.1f}%; largest stabilized weight "
                          f"{self.max_weight:.1f}."]
        lines += [f"- {n}" for n in self.notes]
        return "\n".join(lines) + "\n"


def balance(frame: pd.DataFrame, confounders: list[str]) -> BalanceReport:
    """Balance diagnostics for the Statistician <-> Clinician loop. Reads only ``treated``
    and the confounder columns."""
    d = frame[["treated", *confounders]]
    rep = BalanceReport(n_frame=len(d), n_complete=len(d.dropna()), confounders=confounders)
    if not confounders:
        rep.notes.append("no confounders: nothing to balance")
        return rep
    rep.missing = {c: round(float(d[c].isna().mean()), 4) for c in confounders}
    for c, share in rep.missing.items():
        if share >= MISSING_FLAG:
            rep.flagged.setdefault(c, []).append(f"missing {100 * share:.0f}%")
    cc = d.dropna().reset_index(drop=True)
    n1 = int(cc.treated.sum())
    if min(n1, len(cc) - n1) < SMALL_CELL:
        rep.notes.append(f"fewer than {SMALL_CELL} complete cases in an arm: balance not "
                         "computed")
        return rep
    live = [c for c in confounders if cc[c].nunique() > 1]
    for c in sorted(set(confounders) - set(live)):
        rep.flagged.setdefault(c, []).append("constant in the complete cases")
    if not live:
        return rep
    ps = propensity_scores(cc, live, "treated")
    w = iptw_weights(ps, cc["treated"])
    rep.smd_before = smd(cc, live, "treated").round(4).to_dict()
    rep.smd_after = smd(cc, live, "treated", weights=w).round(4).to_dict()
    rep.ps_extreme = round(float(((ps < PS_EXTREME[0]) | (ps > PS_EXTREME[1])).mean()), 4)
    rep.max_weight = round(float(w.max()), 2)
    for c, v in rep.smd_after.items():
        if v >= SMD_THRESHOLD:
            rep.flagged.setdefault(c, []).append(f"SMD {v:.2f} after weighting")
    return rep


def sensitivity(frame: pd.DataFrame, protocol: TargetTrialProtocol, *, confounders: list[str],
                horizon_days: float | None = None, active_comparator: bool = False,
                sw_bootstrap: int | None = None, mi: dict | None = None):  # fmt: skip
    """SCORING.md item 37 for one analysed frame: S-P and S-W on the complete cases, S-MI on
    the whole frame with the trial's primary method unchanged (``analyze``). ``mi`` overrides
    the S-MI settings (tests only); ``sw_bootstrap`` the S-W resamples (tests only)."""
    from agentic_tte.stats import sensitivity as sens

    d = frame.dropna(subset=confounders).reset_index(drop=True)
    out = sens.Sensitivity(n_frame=len(frame), n_complete=len(d))
    n1 = int(d.treated.sum())
    if not confounders:
        out.notes.append("no confounders: nothing to weight or impute")
        return out
    if min(n1, len(d) - n1) < SMALL_CELL or d.event.sum() < SMALL_CELL:
        out.notes.append(f"fewer than {SMALL_CELL} complete cases in an arm or events: "
                         "S-P and S-W not computed")
    else:
        out.positivity = sens.positivity(propensity_scores(d, confounders, "treated"),
                                         d["treated"])  # fmt: skip
        out.weighting = sens.s_w(d, confounders, horizon_days,
                                 n_bootstrap=sw_bootstrap or sens.SW_BOOTSTRAP)

    def primary(df: pd.DataFrame):
        r = analyze(df, protocol, confounders=confounders, horizon_days=horizon_days,
                    n_bootstrap=0, active_comparator=active_comparator)
        p = r.primary
        if p is None:
            raise ValueError("no primary estimate in an imputed set: " + "; ".join(r.notes))
        return r.primary_method, p.model_dump()

    first = analyze(d, protocol, confounders=confounders, horizon_days=horizon_days,
                    n_bootstrap=0, active_comparator=active_comparator)
    risk_method = "ccw" if first.primary_method == "clone-censor-weight" else "iptw"
    try:
        out.imputation = sens.s_mi(frame, confounders, horizon_days, primary,
                                   risk_method=risk_method, grace=_grace_days(protocol),
                                   **(mi or {}))  # fmt: skip
    except ValueError as e:
        out.notes.append(f"S-MI not computed: {e}")
    return out


def analyze_mi(frame: pd.DataFrame, protocol: TargetTrialProtocol, *, confounders: list[str],
               horizon_days: float | None = None, n_bootstrap: int = 0,
               active_comparator: bool = False, tv: pd.DataFrame | None = None,
               tv_covariates: list[str] | None = None, mi: dict | None = None
               ) -> AnalysisResult:  # fmt: skip
    """statistician-v2's primary (SCORING item 39, B2): missing confounder values are imputed by
    item 37's S-MI method (MICE, 20 imputations, 20 iterations, seed 20261204) and the v2
    analysis (``analyze(version="v2")``: Crump trimming, sequential weights) runs on each
    completed frame; the primary HR and the risk measures are pooled by Rubin's rules. The risk
    measures' variance per imputation comes from its percentile bootstrap interval with item 37's
    200 resamples (``n_bootstrap`` is not used for the imputed sets). Without missing values this
    is ``analyze(version="v2")`` with ``n_bootstrap`` resamples (R4).
    A confounder missing for every patient is left out, with a note.
    ``mi`` overrides the imputation settings (tests only)."""
    import numpy as np
    from scipy import stats as st

    from agentic_tte.stats import sensitivity as sens

    opts = {"m": sens.MI_IMPUTATIONS, "iterations": sens.MI_ITERATIONS, "seed": sens.MI_SEED,
            "n_bootstrap": sens.MI_BOOTSTRAP, **(mi or {})}  # fmt: skip
    empty = [c for c in confounders if frame[c].isna().all()]
    conf = [c for c in confounders if c not in empty]
    kw = dict(horizon_days=horizon_days, active_comparator=active_comparator, version="v2",
              tv=tv, tv_covariates=tv_covariates)  # fmt: skip
    impute = [c for c in conf if frame[c].isna().any()]
    if not impute:
        res = analyze(frame, protocol, confounders=conf, n_bootstrap=n_bootstrap, **kw)
        res.notes += [f"confounder '{c}' is missing for every patient: left out" for c in empty]
        return res
    base = frame.copy()
    base["_na"] = sens.nelson_aalen(base["time"], base["event"])
    sets = sens.mice(base, impute, [*conf, "treated", "event", "_na"], m=opts["m"],
                     iterations=opts["iterations"], seed=opts["seed"],
                     stable=True)  # fmt: skip
    nb = opts["n_bootstrap"]  # item 37's S-MI setting, whatever the run's R4 count
    runs = [analyze(d.drop(columns=["_na"]), protocol, confounders=conf, n_bootstrap=nb, **kw)
            for d in sets]
    prim = [r.primary for r in runs]
    if any(p is None for p in prim):
        first = runs[[p is None for p in prim].index(True)]
        first.notes.append("S-MI (v2 primary): no estimate in an imputed set")
        return first
    pooled = sens.rubin([np.log(p.hr) for p in prim],
                        [((np.log(p.upper) - np.log(p.lower)) / (2 * 1.959963984540054)) ** 2
                         for p in prim])  # fmt: skip
    res = runs[0].model_copy(deep=True)
    method = f"{res.primary_method} (S-MI)"
    res.estimates = [Estimate(method=method, hr=float(np.exp(pooled["estimate"])),
                              lower=float(np.exp(pooled["lower"])),
                              upper=float(np.exp(pooled["upper"])),
                              p=float(2 * st.norm.sf(abs(pooled["estimate"]) / pooled["se"])),
                              n=prim[0].n, events=prim[0].events)]  # fmt: skip
    res.primary_method = method
    res.n_analysed = runs[0].n_analysed
    res.dropped_missing = 0
    res.residual_imbalance = any(bool(r.residual_imbalance) for r in runs)
    res.max_smd_after = max((r.max_smd_after or 0.0) for r in runs) if res.smd_after else None
    p = res.primary
    res.evalue = evalue_hr(p.hr, p.lower, p.upper)
    rms = [r.risk_measures for r in runs]
    res.risk_measures = None
    if horizon_days and all(rm and rm.get("rr") and rm.get("or_") and all(
            k in (rm.get("ci") or {}) for k in ("rr", "or_", "rd")) for rm in rms):  # fmt: skip
        out = {"method": f"{rms[0]['method']} (S-MI)", "horizon_days": horizon_days, "ci": {},
               "n_bootstrap": nb, "failed": sum(rm["failed"] for rm in rms), "seed": None}
        for k in ("rr", "or_", "rd"):
            log = k != "rd"
            q = [np.log(rm[k]) if log else rm[k] for rm in rms]
            u = [(((np.log(rm["ci"][k][1]) - np.log(rm["ci"][k][0])) if log
                   else rm["ci"][k][1] - rm["ci"][k][0]) / (2 * 1.959963984540054)) ** 2
                 for rm in rms]  # fmt: skip
            pk = sens.rubin(q, u)
            f = np.exp if log else float
            out[k] = float(f(pk["estimate"]))
            out["ci"][k] = (float(f(pk["lower"])), float(f(pk["upper"])))
        r1 = float(np.mean([rm["risk_treated"] for rm in rms]))
        r0 = float(np.mean([rm["risk_untreated"] for rm in rms]))
        out |= {"risk_treated": r1, "risk_untreated": r0}
        res.risk_measures = out
        lohi = out["ci"]["rr"]
        res.evalue.update({f"rr_{k}": v for k, v in evalue_rr(out["rr"], *lohi).items()})
    elif horizon_days:
        res.notes.append("S-MI: risk measures not pooled (undefined in an imputed set)")
    res.notes = [n for n in res.notes if not n.startswith("Analysed")] + [
        f"S-MI is the primary (statistician-v2, B2): {opts['m']} imputations, "
        f"{opts['iterations']} iterations, seed {opts['seed']}, {opts['n_bootstrap']} "
        f"bootstrap resamples per imputation; stabilised draws (nearly collinear predictors "
        f"left out, ridge scaled per predictor, as in R's mice); imputed "
        + ", ".join(f"{c} ({100 * frame[c].isna().mean():.0f}% missing)" for c in impute)
        + "; balance and trimming shown for the first imputed set; residual imbalance if any "
        "imputed set has it"] + [f"confounder '{c}' is missing for every patient: left out"
                                 for c in empty]  # fmt: skip
    return res
