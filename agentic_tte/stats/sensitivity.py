"""Pre-registered sensitivity analyses (eval/SCORING.md item 37, confirmed 2026-12-04).

Applied identically to every analysed trial in every arm; the primary analysis is unchanged
and stays the scored result. Three parts:

- **S-P, positivity** (outcome-blind): each arm's propensity distribution, the common support
  (from the larger of the arms' minima to the smaller of their maxima), each arm's share
  outside it, and the number of scores at 0 or 1 (separation).
- **S-W, weighting** for the IPTW analysis: (a) untruncated stabilized weights, (b) stabilized
  weights truncated at the 1st and 99th percentiles within each arm, (c) overlap weights (Li,
  Morgan and Zaslavsky 2018), whose estimand is the average effect in the overlap population
  (ATO), never the ATE. Each arm's weight distribution and Kish effective sample size.
- **S-MI, multiple imputation** of missing confounders by chained equations: 20 imputations,
  20 iterations, fixed seed; continuous confounders by predictive mean matching (5 donors,
  type-1 matching), binary by logistic regression with drawn coefficients. The imputation
  model holds every confounder, treatment, the event indicator and the Nelson-Aalen cumulative
  hazard at each person's time (White and Royston 2009). Each imputed set runs the trial's
  primary method unchanged; log hazard ratios and risk measures are pooled with Rubin's rules
  (risk-measure variance from 200 bootstrap resamples per imputation). Imputation uses the
  outcome, so it is analysis-stage only: nothing from it reaches the design or the balance
  check.

Runs where the data are; only aggregates come out (counts through ``suppress``).
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from scipy import stats as st
from sklearn.linear_model import LogisticRegression

from agentic_tte.stats.balance import iptw_weights, propensity_scores
from agentic_tte.stats.bootstrap import _measures, point_risks
from agentic_tte.stats.survival import cox_hr, km_risk

MI_IMPUTATIONS = 20
MI_ITERATIONS = 20
MI_SEED = 20261204
MI_BOOTSTRAP = 200
PMM_DONORS = 5
SW_BOOTSTRAP = 500  # the scored runs' resamples (item 31) for S-W's risk measures
SEPARATED = 1e-10  # a propensity score within this of 0 or 1 counts as separation
SCHEMES = ("untruncated", "per_arm", "overlap")
_Z = 1.959963984540054


# --- S-P positivity ---------------------------------------------------------------------------

class Positivity(BaseModel):
    n: int
    quantiles: dict[str, dict[str, float]]  # arm -> min, p1, p5, p50, p95, p99, max
    support: tuple[float, float]
    outside: dict[str, float]  # arm -> share outside the common support
    separated: int  # scores at 0 or 1
    legacy_extreme: float  # share outside 0.05-0.95 (the balance check's figure)


def positivity(ps: pd.Series | np.ndarray, treated: pd.Series | np.ndarray) -> Positivity:
    p, a = np.asarray(ps, dtype=float), np.asarray(treated).astype(bool)
    qs = {"min": 0, "p1": 1, "p5": 5, "p50": 50, "p95": 95, "p99": 99, "max": 100}
    arms = {"treatment": p[a], "comparator": p[~a]}
    quant = {k: {n: float(np.percentile(v, q)) for n, q in qs.items()} for k, v in arms.items()}
    lo = max(v.min() for v in arms.values())
    hi = min(v.max() for v in arms.values())
    return Positivity(
        n=len(p), quantiles=quant, support=(float(lo), float(hi)),
        outside={k: float(((v < lo) | (v > hi)).mean()) for k, v in arms.items()},
        separated=int(((p <= SEPARATED) | (p >= 1 - SEPARATED)).sum()),
        legacy_extreme=float(((p < 0.05) | (p > 0.95)).mean()))  # fmt: skip


# --- S-W weighting ----------------------------------------------------------------------------

def scheme_weights(ps: pd.Series | np.ndarray, treated: pd.Series | np.ndarray,
                   scheme: str) -> np.ndarray:  # fmt: skip
    """Weights of one S-W scheme. Untruncated stabilized weights are infinite at a propensity
    of exactly 0 or 1; the caller reports that rather than hiding it."""
    p, a = np.asarray(ps, dtype=float), np.asarray(treated).astype(bool)
    if scheme == "overlap":
        return np.where(a, 1 - p, p)
    with np.errstate(divide="ignore"):
        w = np.asarray(iptw_weights(pd.Series(p), pd.Series(a.astype(int)), truncate=None))
    if scheme == "untruncated":
        return w
    if scheme == "per_arm":
        out = w.copy()
        for g in (a, ~a):
            lo, hi = np.quantile(w[g], (0.01, 0.99))
            out[g] = np.clip(w[g], lo, hi)
        return out
    raise ValueError(f"unknown weighting scheme '{scheme}'")


def weight_summary(w: np.ndarray, treated: pd.Series | np.ndarray) -> dict[str, dict[str, float]]:
    """Per arm: minimum, 1st, 50th and 99th percentiles, maximum, Kish effective size."""
    a = np.asarray(treated).astype(bool)
    out = {}
    for k, g in (("treatment", a), ("comparator", ~a)):
        v = w[g]
        fin = v[np.isfinite(v)]
        out[k] = {"min": float(v.min()), "p1": float(np.percentile(fin, 1)),
                  "p50": float(np.percentile(fin, 50)), "p99": float(np.percentile(fin, 99)),
                  "max": float(v.max()),
                  "ess": float(v.sum() ** 2 / (v ** 2).sum()) if np.isfinite(v).all()
                  else float("nan")}  # fmt: skip
    return out


def _scheme_risks(d: pd.DataFrame, horizon: float, covariates: list[str],
                  scheme: str) -> tuple[float, float]:  # fmt: skip
    b = d.copy()
    b["_w"] = scheme_weights(propensity_scores(b, covariates, "treated"), b["treated"], scheme)
    if not np.isfinite(b["_w"]).all():
        raise ValueError("infinite weights")
    b = b[b["_w"] > 0]
    return (km_risk(b[b.treated == 1], horizon, weights="_w"),
            km_risk(b[b.treated == 0], horizon, weights="_w"))  # fmt: skip


def _boot(d: pd.DataFrame, n: int, seed: int, risks) -> dict[str, list[float]]:
    """Bootstrap draws of log RR, log OR and RD; ``risks(b)`` refits on each resample."""
    rng = np.random.default_rng(seed)
    out: dict[str, list[float]] = {"rr": [], "or_": [], "rd": []}
    for _ in range(n):
        b = d.iloc[rng.integers(0, len(d), len(d))].reset_index(drop=True)
        b["person_id"] = np.arange(len(b))
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                m = _measures(*risks(b))
        except Exception:  # noqa: BLE001 - a failed refit is left out, and counted by length
            continue
        if not m["rr"] or not m["or_"] or m["rr"] <= 0 or m["or_"] <= 0:
            continue
        out["rr"].append(np.log(m["rr"]))
        out["or_"].append(np.log(m["or_"]))
        out["rd"].append(m["rd"])
    return out


def _risk_block(r1: float, r0: float, draws: dict[str, list[float]], n: int, *,
                method: str, horizon: float) -> dict:  # fmt: skip
    """RiskMeasures-shaped dict (percentile CIs), as the Concordance agent reads it."""
    m = _measures(r1, r0)
    ci = {}
    for k, v in draws.items():
        if len(v) >= 0.9 * n:
            lo, hi = np.percentile(v, [2.5, 97.5])
            ci[k] = (float(np.exp(lo)), float(np.exp(hi))) if k != "rd" else (float(lo), float(hi))
    return {"method": method, "horizon_days": horizon, "risk_treated": r1, "risk_untreated": r0,
            "rr": m["rr"], "or_": m["or_"], "rd": m["rd"], "ci": ci, "n_bootstrap": n,
            "failed": n - min(len(v) for v in draws.values())}  # fmt: skip


class Weighting(BaseModel):
    scheme: str
    estimand: str  # ATE or ATO
    analysis: dict | None = None  # AnalysisResult-shaped: primary_method, estimates, risks
    weights: dict[str, dict[str, float]] = Field(default_factory=dict)
    note: str = ""


def s_w(d: pd.DataFrame, confounders: list[str], horizon: float | None, *,
        n_bootstrap: int = SW_BOOTSTRAP, seed: int = MI_SEED) -> list[Weighting]:  # fmt: skip
    """S-W on complete cases ``d`` (treated, time, event, confounders)."""
    ps = propensity_scores(d, confounders, "treated")
    out = []
    for scheme in SCHEMES:
        w = scheme_weights(ps, d["treated"], scheme)
        res = Weighting(scheme=scheme, estimand="ATO" if scheme == "overlap" else "ATE",
                        weights=weight_summary(w, d["treated"]))  # fmt: skip
        if not np.isfinite(w).all():
            res.note = (f"{int((~np.isfinite(w)).sum())} infinite weights (propensity 0 or 1): "
                        "not estimable")
            out.append(res)
            continue
        b = d.assign(_w=w)[w > 0]  # an overlap weight of 0 (a score of 0 or 1) adds nothing
        method = f"iptw-{scheme}"
        try:
            hr = cox_hr(b, weights="_w")
        except Exception as e:  # noqa: BLE001 - reported for this scheme, never fatal
            res.note = f"Cox fit failed: {e}"
            out.append(res)
            continue
        res.analysis = {"primary_method": method, "estimates": [{
            "method": method, "hr": hr.hr, "lower": hr.lower, "upper": hr.upper, "p": hr.p,
            "n": hr.n, "events": hr.events}]}  # fmt: skip
        if horizon:
            try:
                r1, r0 = _scheme_risks(d, horizon, confounders, scheme)
            except Exception as e:  # noqa: BLE001 - reported for this scheme, never fatal
                res.note = f"risks failed: {e}"
                out.append(res)
                continue
            draws = _boot(d, n_bootstrap, seed,
                          lambda b, s=scheme: _scheme_risks(b, horizon, confounders, s))
            res.analysis["risk_measures"] = _risk_block(r1, r0, draws, n_bootstrap,
                                                        method=method, horizon=horizon)
        out.append(res)
    return out


# --- S-MI multiple imputation -------------------------------------------------------------------

def nelson_aalen(time: np.ndarray, event: np.ndarray) -> np.ndarray:
    """Marginal Nelson-Aalen cumulative hazard at each person's own time."""
    t, e = np.asarray(time, dtype=float), np.asarray(event).astype(int)
    u, inv = np.unique(t, return_inverse=True)
    deaths = np.bincount(inv, weights=e, minlength=len(u))
    leaving = np.bincount(inv, minlength=len(u))
    at_risk = len(t) - np.concatenate([[0], np.cumsum(leaving)[:-1]])
    return np.cumsum(deaths / at_risk)[inv]


def _binary(v: pd.Series) -> bool:
    return set(v.dropna().unique()) <= {0, 1}


def _design(x: pd.DataFrame) -> np.ndarray:
    z = (x - x.mean()) / x.std(ddof=0).replace(0, 1)
    return np.column_stack([np.ones(len(z)), z.to_numpy(dtype=float)])


STABLE_RIDGE = 1e-5  # statistician-v2 (item 39): ridge on the diagonal, as in R's mice
STABLE_COLLINEAR = 0.99  # statistician-v2: predictors this correlated are left out, as in mice


def _ridge(xtx: np.ndarray, stable: bool) -> np.ndarray:
    if not stable:
        return xtx + 1e-6 * np.eye(xtx.shape[0])
    return xtx + STABLE_RIDGE * np.diag(np.maximum(np.diag(xtx), 1e-8))


def _cov(inv: np.ndarray, stable: bool) -> np.ndarray:
    return (inv + inv.T) / 2 if stable else inv


def _mvn(rng, mean: np.ndarray, cov: np.ndarray, stable: bool) -> np.ndarray:
    """One normal draw; ``stable`` draws through the eigen-decomposition with negative
    eigenvalues (rounding) set to zero, the nearest valid covariance."""
    if not stable:
        return rng.multivariate_normal(mean, cov)
    vals, vecs = np.linalg.eigh(cov)
    return mean + vecs @ (np.sqrt(np.clip(vals, 0, None)) * rng.standard_normal(len(mean)))


def _predictors(x: pd.DataFrame, y: pd.Series, observed: np.ndarray) -> pd.DataFrame:
    """statistician-v2: leave out predictors nearly identical to the target or to an earlier
    predictor (|r| > 0.99 among the target's observed rows), as R's mice does."""
    xo = x[observed]
    keep = []
    for c in x.columns:
        v = xo[c]
        if v.std() == 0:  # constant where the target is observed: no information
            continue
        r_y = np.corrcoef(v, y[observed])[0, 1] if y[observed].std() > 0 else 0.0
        if abs(r_y) > STABLE_COLLINEAR:
            continue
        if any(xo[k].std() > 0 and abs(np.corrcoef(v, xo[k])[0, 1]) > STABLE_COLLINEAR
               for k in keep):  # fmt: skip
            continue
        keep.append(c)
    return x[keep]


def _draw_logistic(rng, x_obs, y_obs, x_mis, stable: bool = False) -> np.ndarray:
    fit = LogisticRegression(C=1e6, max_iter=1000, fit_intercept=False).fit(x_obs, y_obs)
    beta = fit.coef_.ravel()
    p = 1 / (1 + np.exp(-(x_obs @ beta)))
    info = _ridge((x_obs * (p * (1 - p))[:, None]).T @ x_obs, stable)
    draw = _mvn(rng, beta, _cov(np.linalg.inv(info), stable), stable)
    return (rng.random(len(x_mis)) < 1 / (1 + np.exp(-(x_mis @ draw)))).astype(float)


def _draw_pmm(rng, x_obs, y_obs, x_mis, stable: bool = False, k: int = PMM_DONORS) -> np.ndarray:
    beta, *_ = np.linalg.lstsq(x_obs, y_obs, rcond=None)
    resid = y_obs - x_obs @ beta
    df = max(len(y_obs) - x_obs.shape[1], 1)
    sigma2 = float(resid @ resid) / rng.chisquare(df)
    cov = _cov(sigma2 * np.linalg.inv(_ridge(x_obs.T @ x_obs, stable)), stable)
    draw = _mvn(rng, beta, cov, stable)
    yhat_obs, yhat_mis = x_obs @ beta, x_mis @ draw  # type-1 matching
    order = np.argsort(yhat_obs)
    sorted_hat, sorted_y = yhat_obs[order], y_obs[order]
    pos = np.searchsorted(sorted_hat, yhat_mis)
    k = min(k, len(sorted_hat))
    window = pos[:, None] + np.arange(-k, k)[None, :]
    window = np.clip(window, 0, len(sorted_hat) - 1)
    dist = np.abs(sorted_hat[window] - yhat_mis[:, None])
    nearest = np.take_along_axis(window, np.argsort(dist, axis=1)[:, :k], axis=1)
    pick = nearest[np.arange(len(yhat_mis)), rng.integers(0, k, len(yhat_mis))]
    return sorted_y[pick]


def mice(df: pd.DataFrame, impute: list[str], predictors: list[str], *, m: int = MI_IMPUTATIONS,
         iterations: int = MI_ITERATIONS, seed: int = MI_SEED,
         stable: bool = False) -> list[pd.DataFrame]:  # fmt: skip
    """``m`` completed copies of ``df``: each column of ``impute`` filled from all other
    ``predictors`` (and the other imputed columns), by chained equations. ``stable``
    (statistician-v2, item 39) leaves out nearly collinear predictors and scales the ridge
    to each predictor, as R's mice does; item 37's analyses keep the default."""
    rng = np.random.default_rng(seed)
    cols = list(dict.fromkeys([*impute, *predictors]))
    miss = {c: df[c].isna().to_numpy() for c in impute}
    kinds = {c: _binary(df[c]) for c in impute}
    out = []
    for _ in range(m):
        cur = df[cols].astype(float).copy()
        for c in impute:  # start from random observed values
            obs = cur.loc[~miss[c], c].to_numpy()
            cur.loc[miss[c], c] = rng.choice(obs, miss[c].sum())
        for _ in range(iterations):
            for c in impute:
                if not miss[c].any():
                    continue
                o, mi = ~miss[c], miss[c]
                pred = cur.drop(columns=[c])
                if stable:
                    pred = _predictors(pred, cur[c], o)
                x = _design(pred)
                y = cur[c].to_numpy()
                draw = (_draw_logistic if kinds[c] else _draw_pmm)(rng, x[o], y[o], x[mi],
                                                                     stable)
                cur.loc[mi, c] = draw
        done = df.copy()
        for c in impute:
            done[c] = cur[c].to_numpy()
        out.append(done)
    return out


def rubin(q: list[float], u: list[float]) -> dict[str, float]:
    """Rubin's rules for estimates ``q`` with variances ``u``: the pooled estimate, its
    standard error, 95% limits on the t distribution (Rubin's degrees of freedom) and the
    fraction of missing information."""
    q, u = np.asarray(q, dtype=float), np.asarray(u, dtype=float)
    m = len(q)
    qbar, w = float(q.mean()), float(u.mean())
    b = float(q.var(ddof=1)) if m > 1 else 0.0
    t = w + (1 + 1 / m) * b
    r = (1 + 1 / m) * b / w if w > 0 else float("inf")
    df = (m - 1) * (1 + 1 / r) ** 2 if b > 0 else float("inf")
    tq = st.t.ppf(0.975, df) if np.isfinite(df) else _Z
    fmi = (r + 2 / (df + 3)) / (r + 1) if np.isfinite(df) else 0.0
    se = float(np.sqrt(t))
    return {"estimate": qbar, "se": se, "lower": qbar - tq * se, "upper": qbar + tq * se,
            "df": float(df), "fmi": float(fmi), "within": w, "between": b}  # fmt: skip


class Imputation(BaseModel):
    imputed: dict[str, float] = Field(default_factory=dict)  # column -> share missing
    m: int = MI_IMPUTATIONS
    iterations: int = MI_ITERATIONS
    seed: int = MI_SEED
    analysis: dict | None = None  # AnalysisResult-shaped, pooled
    fmi: dict[str, float] = Field(default_factory=dict)  # measure -> fraction missing info
    note: str = ""


def s_mi(frame: pd.DataFrame, confounders: list[str], horizon: float | None, analyse, *,
         risk_method: str, grace: float | None, m: int = MI_IMPUTATIONS,
         iterations: int = MI_ITERATIONS, seed: int = MI_SEED,
         n_bootstrap: int = MI_BOOTSTRAP) -> Imputation:  # fmt: skip
    """S-MI. ``analyse(df)`` runs the trial's primary method on one completed frame and
    returns ``(method, HazardRatio-like dict)``; ``risk_method`` is "ccw" or "iptw"."""
    impute = [c for c in confounders if frame[c].isna().any()]
    res = Imputation(imputed={c: round(float(frame[c].isna().mean()), 4) for c in impute},
                     m=m, iterations=iterations, seed=seed)  # fmt: skip
    if not impute:
        res.note = "no confounder is missing: S-MI is the primary analysis"
        return res
    base = frame.copy()
    base["_na"] = nelson_aalen(base["time"], base["event"])
    predictors = [*confounders, "treated", "event", "_na"]
    sets = mice(base, impute, predictors, m=m, iterations=iterations, seed=seed)
    q, u, rq = [], [], {"rr": [], "or_": [], "rd": []}
    ru: dict[str, list[float]] = {k: [] for k in rq}
    method, n_tot, ev_tot = None, 0, 0
    for i, d in enumerate(sets):
        d = d.drop(columns=["_na"])
        method, hr = analyse(d)
        q.append(np.log(hr["hr"]))
        u.append(((np.log(hr["upper"]) - np.log(hr["lower"])) / (2 * _Z)) ** 2)
        n_tot, ev_tot = hr["n"], hr["events"]
        if horizon:
            r1, r0 = point_risks(d, horizon, method=risk_method, covariates=confounders,
                                 grace=grace)  # fmt: skip
            mm = _measures(r1, r0)
            draws = _boot(d, n_bootstrap, seed + i, lambda b: point_risks(
                b, horizon, method=risk_method, covariates=confounders, grace=grace))
            if mm["rr"] and mm["or_"] and min(len(v) for v in draws.values()) >= 0.9 * n_bootstrap:
                for k, v in (("rr", np.log(mm["rr"])), ("or_", np.log(mm["or_"])),
                             ("rd", mm["rd"])):  # fmt: skip
                    rq[k].append(v)
                    ru[k].append(float(np.var(draws[k], ddof=1)))
    pooled = rubin(q, u)
    res.fmi["hr"] = pooled["fmi"]
    est = {"method": f"{method} (S-MI)", "hr": float(np.exp(pooled["estimate"])),
           "lower": float(np.exp(pooled["lower"])), "upper": float(np.exp(pooled["upper"])),
           "p": float(2 * st.norm.sf(abs(pooled["estimate"]) / pooled["se"])),
           "n": n_tot, "events": ev_tot}  # fmt: skip
    res.analysis = {"primary_method": est["method"], "estimates": [est]}
    if horizon and len(rq["rd"]) == m:
        rm: dict = {"method": f"{risk_method} (S-MI)", "horizon_days": horizon, "ci": {},
                    "n_bootstrap": n_bootstrap}  # fmt: skip
        for k in rq:
            p = rubin(rq[k], ru[k])
            res.fmi[k] = p["fmi"]
            f = np.exp if k != "rd" else float
            rm[k] = float(f(p["estimate"]))
            rm["ci"][k] = (float(f(p["lower"])), float(f(p["upper"])))
        res.analysis["risk_measures"] = rm
    elif horizon:
        res.note = "risk measures not pooled: a measure was undefined in some imputations"
    return res


# --- all three ----------------------------------------------------------------------------------

class Sensitivity(BaseModel):
    """Item 37's results for one run. Aggregates only."""

    n_frame: int
    n_complete: int
    positivity: Positivity | None = None
    weighting: list[Weighting] = Field(default_factory=list)
    imputation: Imputation | None = None
    notes: list[str] = Field(default_factory=list)

    def to_markdown(self) -> str:
        from agentic_tte.omop.gate import suppress

        lines = ["# Sensitivity analyses (SCORING.md item 37)", "",
                 f"Frame {suppress(self.n_frame)}, complete cases {suppress(self.n_complete)}. "
                 "The primary analysis is unchanged and stays the scored result.", ""]
        if self.positivity:
            p = self.positivity
            lines += ["## S-P positivity (outcome-blind)", "",
                      f"Common support {p.support[0]:.4f} to {p.support[1]:.4f}; outside it: "
                      + ", ".join(f"{k} {100 * v:.1f}%" for k, v in p.outside.items())
                      + f"; scores at 0 or 1: {p.separated}; outside 0.05-0.95: "
                      f"{100 * p.legacy_extreme:.1f}%.", "",
                      "| Arm | min | p1 | p5 | p50 | p95 | p99 | max |",
                      "|---|---|---|---|---|---|---|---|"]
            lines += [f"| {k} | " + " | ".join(f"{v:.4f}" for v in q.values()) + " |"
                      for k, q in p.quantiles.items()]
            lines.append("")
        if self.weighting:
            lines += ["## S-W weighting", "",
                      "| Scheme | Estimand | Arm | min | p1 | p50 | p99 | max | ESS | Note |",
                      "|---|---|---|---|---|---|---|---|---|---|"]
            for w in self.weighting:
                for arm, s in w.weights.items():
                    lines.append(f"| {w.scheme} | {w.estimand} | {arm} | {s['min']:.3g} | "
                                 f"{s['p1']:.3g} | {s['p50']:.3g} | {s['p99']:.3g} | "
                                 f"{s['max']:.3g} | {s['ess']:.0f} | {w.note or '–'} |")
            lines.append("")
        if self.imputation:
            i = self.imputation
            lines += ["## S-MI multiple imputation", "",
                      f"{i.m} imputations, {i.iterations} iterations, seed {i.seed}. Imputed: "
                      + (", ".join(f"{c} ({100 * v:.0f}% missing)" for c, v in i.imputed.items())
                         or "none")
                      + (f". {i.note}" if i.note else "") + ".", ""]
            if i.fmi:
                lines.append("Fraction of missing information: "
                             + ", ".join(f"{k} {v:.2f}" for k, v in i.fmi.items()) + ".")
            lines.append("")
        lines += [f"- {n}" for n in self.notes]
        lines.append("\nEffect estimates are in sensitivity.json and are read only by the "
                     "Concordance agent at unblinding.")
        return "\n".join(lines) + "\n"
