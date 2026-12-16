"""Draw the manuscript's result figures from eval/results (no patient data).

Run from the repository root:  .venv/Scripts/python.exe manuscript/make_figures.py
Writes PDF (for LaTeX) and PNG (for a quick look) to manuscript/latex/figures/.

Numbers come from the scored result files. Where a value exists only in a
Markdown table (held-out set, SUP-ICU sensitivity, fault injection, kappa,
reference agreement), it is copied here with the file it came from.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.ticker import NullFormatter  # noqa: E402

from agentic_tte.agents.concordance import clopper_pearson  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "eval" / "results"
OUT = ROOT / "manuscript" / "latex" / "figures"

# Reference palette, fixed order (dataviz skill, references/palette.md).
BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET = (
    "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2")
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "font.size": 8,
    "axes.edgecolor": INK2,
    "axes.labelcolor": INK,
    "axes.linewidth": 0.6,
    "xtick.color": INK2,
    "ytick.color": INK2,
    "xtick.labelcolor": INK,
    "ytick.labelcolor": INK,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "legend.frameon": False,
    "pdf.fonttype": 42,
})


def save(fig, name):
    for ext in ("pdf", "png"):
        fig.savefig(OUT / f"{name}.{ext}", dpi=300, bbox_inches="tight")
    plt.close(fig)
    print("wrote", name)


def panel_tag(ax, tag):
    ax.text(-0.02, 1.04, tag, transform=ax.transAxes, fontsize=10,
            fontweight="bold", ha="right", va="bottom", color=INK)


# ---------------------------------------------------------------- agreement
def core_rows():
    """Scored core trials from both arms; shared estimates shown once."""
    rows = {}
    for arm, f in (("autonomous", "e5_agreement_mimic-autonomous-2.json"),
                   ("rule book", "e5_agreement_mimic-secondary.json")):
        d = json.loads((RES / f).read_text(encoding="utf-8"))
        for t in d["Core set (primary agreement set)"]["trials"]:
            if t["theta_e"] is None:
                continue
            key = (t["trial"], round(t["theta_e"], 6))
            if key in rows:
                rows[key]["arm"] = "both arms"
                continue
            ratio = t["kind"] != "RD"
            f_ = math.exp if ratio else (lambda x: x)
            ce = (f_(t["theta_e"]), f_(t["theta_e"] - 1.96 * t["se_e"]),
                  f_(t["theta_e"] + 1.96 * t["se_e"]))
            cr = (f_(t["theta_r"]), f_(t["theta_r"] - 1.96 * t["se_r"]),
                  f_(t["theta_r"] + 1.96 * t["se_r"]))
            rows[key] = dict(trial=t["trial"], kind=t["kind"], arm=arm,
                             set="core", emu=ce, rct=cr,
                             agree=t["standardized"])
    return list(rows.values())


# Held-out set: breadth_mimic-v1_vs_v2.md (RSI, BICARICU-2; the CA-fix rerun
# gave the same estimates, eval/check_no_change.py) and
# breadth_mimic-v1.1_v2.1_after-fixes.md (SUP-ICU); published values from
# sections/trials.tex.
HELD_OUT = [
    dict(trial="RSI", kind="RD", arm="CA, CA-fix", set="held-out",
         emu=(-2.19, -11.8, 7.45), rct=(-0.8, -4.5, 2.9), agree=True),
    dict(trial="BICARICU-2", kind="RD", arm="CA, CA-fix", set="held-out",
         emu=(23.6, -3.01, 50.1), rct=(0.4, -7.2, 8.0), agree=True),
    dict(trial="SUP-ICU", kind="RR", arm="B-fix", set="held-out",
         emu=(1.57, 0.88, 2.80), rct=(1.02, 0.91, 1.13), agree=True),
    dict(trial="SUP-ICU", kind="RR", arm="CA-fix", set="held-out",
         emu=(1.40, 1.25, 1.56), rct=(1.02, 0.91, 1.13), agree=False),
]


def fig_forest():
    rows = core_rows() + HELD_OUT
    ratio = [r for r in rows if r["kind"] != "RD"]
    rd = [r for r in rows if r["kind"] == "RD"]
    fig, axes = plt.subplots(
        2, 1, figsize=(7.0, 4.6),
        gridspec_kw={"height_ratios": [len(ratio), len(rd)], "hspace": 0.45})
    for ax, group, log, tag, xlabel in (
            (axes[0], ratio, True, "a", "Ratio (HR, RR or OR), log scale"),
            (axes[1], rd, False, "b", "Risk difference (percentage points)")):
        n = len(group)
        for i, r in enumerate(group):
            y = n - 1 - i
            for (est, lo, hi), dy, color, mk in ((r["emu"], 0.15, BLUE, "o"),
                                                 (r["rct"], -0.15, INK, "s")):
                ax.plot([lo, hi], [y + dy, y + dy], color=color, lw=1.4,
                        solid_capstyle="round")
                ax.plot(est, y + dy, mk, color=color, ms=4.5, mec="white",
                        mew=0.8, zorder=3)
            label = f"{r['trial']} ({r['kind']})"
            sub = f"{r['set']}, {r['arm']}"
            ax.text(-0.02, y + 0.12, label, transform=ax.get_yaxis_transform(),
                    ha="right", va="center", color=INK, fontsize=8)
            ax.text(-0.02, y - 0.22, sub, transform=ax.get_yaxis_transform(),
                    ha="right", va="center", color=INK2, fontsize=6.5)
            ax.text(1.02, y, "agrees" if r["agree"] else "differs",
                    transform=ax.get_yaxis_transform(), ha="left",
                    va="center", fontsize=7.5,
                    color=INK if r["agree"] else INK2,
                    fontweight="bold" if r["agree"] else "normal")
        ax.axvline(1 if log else 0, color=INK2, lw=0.6, ls=(0, (3, 3)))
        if log:
            ax.set_xscale("log")
            ax.xaxis.set_minor_formatter(NullFormatter())
            ax.set_xticks([0.25, 0.5, 1, 2, 4, 8])
            ax.set_xticklabels(["0.25", "0.5", "1", "2", "4", "8"])
            ax.set_xlim(0.2, 12)
        ax.set_ylim(-0.6, n - 0.4)
        ax.set_yticks([])
        ax.spines["left"].set_visible(False)
        ax.grid(axis="x", color=GRID, lw=0.5)
        ax.set_axisbelow(True)
        ax.set_xlabel(xlabel)
        ax.text(1.02, n - 0.35, "Std. diff.", transform=ax.get_yaxis_transform(),
                ha="left", va="bottom", fontsize=7, color=INK2)
        panel_tag(ax, tag)
    axes[0].legend(
        handles=[plt.Line2D([], [], color=BLUE, marker="o", lw=1.4, ms=4.5,
                            label="Emulation (95% CI)"),
                 plt.Line2D([], [], color=INK, marker="s", lw=1.4, ms=4.5,
                            label="Published RCT (95% CI)")],
        loc="lower left", bbox_to_anchor=(0, 1.02), ncol=2, fontsize=7.5)
    save(fig, "fig_forest")


# ---------------------------------------------------------------- stage grid
OUTCOME = {  # code: (label, colour)
    "E": ("Estimate", BLUE),
    "F": ("No analysis frame", ORANGE),
    "S": ("Below S8", AQUA),
    "R": ("Red gate", YELLOW),
    "A": ("Stopped by audit", MAGENTA),
    "V": ("Stopped at review", GREEN),
    "C": ("Software crash", VIOLET),
}
CELL_TEXT = {"E": "Est.", "F": "No frame", "S": "S8", "R": "Red",
             "A": "Audit", "V": "Review", "C": "Crash"}

# Ledgers: ledger_mimic-autonomous-2, ledger_mimic-secondary (core);
# breadth_mimic-v1_vs_v2.md and breadth_mimic-v1.1_v2.1_after-fixes.md.
CORE = [  # trial, emulable label, autonomous, rule book
    ("ACURASYS", False, "E", "V"), ("CRISTAL", False, "F", "E"),
    ("APROCCHSS", None, "S", "S"), ("CHEST", False, "R", "R"),
    ("ADRENAL", True, "E", "E"), ("HYDRAREA", False, "F", "F"),
    ("BICAR-ICU", False, "F", "F"), ("CAPE COD", False, "E", "E"),
    ("STARRT-AKI", False, "E", "E"), ("EvK", True, "E", "E"),
    ("ECLS-SHOCK", False, "F", "S"), ("LOVIT", False, "F", "F"),
]
HELD = [  # trial, emulable label, B, CA, B-fix, CA-fix
    ("SUP-ICU", False, "C", "C", "E", "E"),
    ("RSI", True, "E", "E", "E*", "E"),
    ("SOAP II", True, "A", "A", "A", "A"),
    ("VIOLET", False, "F", "F", "F", "F"),
    ("ROSE", None, "S", "S", "S", "S"),
    ("BICARICU-2", False, "C", "E", "A", "E"),
    ("NCT03872011", False, "A", "A", "A", "A"),
    ("CATS", None, "S", "S", "S", "S"),
    ("DESIRE", False, "A", "A", "A", "A"),
    ("Tongyoo", False, "R", "R", "R", "R"),
]


def draw_grid(ax, rows, cols, tag, title):
    n = len(rows)
    for i, row in enumerate(rows):
        y = n - 1 - i
        name, label, *cells = row
        lab = {True: "emulable", False: "not emulable", None: "below S8"}[label]
        ax.text(-0.1, y, name, ha="right", va="center", fontsize=8, color=INK)
        ax.text(len(cols) + 0.05, y, lab, ha="left", va="center", fontsize=7,
                color=INK if label else INK2,
                fontweight="bold" if label else "normal")
        for j, c in enumerate(cells):
            code = c.rstrip("*")
            ax.add_patch(plt.Rectangle((j + 0.04, y - 0.44), 0.92, 0.88,
                                       color=OUTCOME[code][1], lw=0))
            txt = CELL_TEXT[code] + ("†" if c.endswith("*") else "")
            ax.text(j + 0.5, y, txt, ha="center", va="center", fontsize=7,
                    color="white" if code in "EVC" else INK,
                    fontweight="bold" if code == "E" else "normal")
    for j, c in enumerate(cols):
        ax.text(j + 0.5, n - 0.3, c, ha="center", va="bottom", fontsize=7.5,
                color=INK)
    ax.text(len(cols) + 0.05, n - 0.3, "Clinician label", ha="left",
            va="bottom", fontsize=7, color=INK2)
    ax.set_xlim(-0.05, len(cols) + 1.6)
    ax.set_ylim(-0.6, n + 1.3)
    ax.axis("off")
    ax.text(-0.1, n + 0.75, tag, ha="right", va="bottom", fontsize=10,
            fontweight="bold", color=INK)
    ax.text(0, n + 0.75, title, ha="left", va="bottom", fontsize=8.5,
            color=INK)


def fig_stages():
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 3.7),
                               gridspec_kw={"width_ratios": [2.6, 3.8],
                                            "wspace": 0.55})
    draw_grid(a, CORE, ["Autonomous", "Rule book"], "a",
              "Core set (development, 12 trials)")
    draw_grid(b, HELD, ["B", "CA", "B-fix", "CA-fix"], "b",
              "Held-out set (10 trials)")
    fig.legend(handles=[Patch(color=c, label=l) for l, c in OUTCOME.values()],
               loc="lower center", ncol=7, fontsize=7, handlelength=1.2,
               bbox_to_anchor=(0.5, -0.04))
    fig.text(0.5, -0.09, "† analysed, but no risk measure, so it counts "
             "as a failure.", ha="center", fontsize=6.5, color=INK2)
    save(fig, "fig_stages")


# ---------------------------------------------------------------- decisions
DECISIONS = [  # run, set, sensitivity (k, n), specificity (k, n)
    ("B", "held-out", (1, 2), (6, 6)),
    ("CA", "held-out", (1, 2), (5, 6)),
    ("B-fix", "held-out", (1, 2), (5, 6)),
    ("CA-fix", "held-out", (1, 2), (4, 6)),
    ("Autonomous", "core", (2, 2), (6, 9)),
    ("Rule book", "core", (2, 2), (5, 8)),
]


def fig_decisions():
    fig, axes = plt.subplots(1, 2, figsize=(6.4, 2.5), sharey=True,
                             gridspec_kw={"wspace": 0.12})
    n = len(DECISIONS)
    for ax, idx, title, tag in ((axes[0], 2, "Sensitivity: emulated when "
                                 "emulable", "a"),
                                (axes[1], 3, "Specificity: refused when not "
                                 "emulable", "b")):
        for i, row in enumerate(DECISIONS):
            y = n - 1 - i
            k, m = row[idx]
            lo, hi = clopper_pearson(k, m)
            color = BLUE if row[1] == "held-out" else ORANGE
            ax.plot([lo * 100, hi * 100], [y, y], color=color, lw=1.6,
                    solid_capstyle="round")
            ax.plot(k / m * 100, y, "o", color=color, ms=5, mec="white",
                    mew=0.8, zorder=3)
            ax.text(103, y, f"{k}/{m}", va="center", fontsize=7.5, color=INK)
        ax.set_xlim(0, 112)
        ax.set_xticks([0, 25, 50, 75, 100])
        ax.set_xlabel("% (exact 95% CI)")
        ax.grid(axis="x", color=GRID, lw=0.5)
        ax.set_axisbelow(True)
        ax.set_title(title, loc="left", fontsize=8.5, color=INK)
        panel_tag(ax, tag)
    axes[0].set_yticks(range(n))
    axes[0].set_yticklabels([r[0] for r in DECISIONS][::-1])
    axes[0].tick_params(axis="y", length=0)
    axes[0].spines["left"].set_visible(False)
    axes[1].spines["left"].set_visible(False)
    axes[1].tick_params(axis="y", length=0)
    fig.legend(handles=[plt.Line2D([], [], color=BLUE, marker="o", lw=1.6,
                                   label="Held-out set (test)"),
                        plt.Line2D([], [], color=ORANGE, marker="o", lw=1.6,
                                   label="Core set (development)")],
               loc="lower center", ncol=2, fontsize=7.5,
               bbox_to_anchor=(0.5, -0.2))
    save(fig, "fig_decisions")


# ---------------------------------------------------------------- SUP-ICU
SUPICU = [  # analysis, (B-fix), (CA-fix); breadth_mimic-v1.1_v2.1_after-fixes
    ("Primary", (1.57, 0.88, 2.80), (1.40, 1.25, 1.56)),
    ("S-W untruncated", (1.26, 1.18, 1.34), (1.20, 1.13, 1.27)),
    ("S-W per-arm truncation", (1.31, 1.24, 1.38), (1.26, 1.19, 1.33)),
    ("S-W overlap weights", (1.25, 1.18, 1.32), (1.18, 1.13, 1.25)),
    ("Multiple imputation", (2.10, 0.60, 7.29), (1.64, 0.62, 4.34)),
]


def fig_supicu():
    fig, ax = plt.subplots(figsize=(5.2, 2.5))
    n = len(SUPICU)
    ax.axvspan(0.91, 1.13, color=GRID, lw=0)
    ax.axvline(1.02, color=INK, lw=1.0)
    ax.text(1.02, n - 0.25, "Published RCT: RR 1.02 (0.91–1.13)",
            ha="center", va="bottom", fontsize=6.5, color=INK,
            bbox=dict(facecolor="white", edgecolor="none", pad=1))
    for i, (name, b, ca) in enumerate(SUPICU):
        y = n - 1 - i
        for (est, lo, hi), dy, color in ((b, 0.14, BLUE), (ca, -0.14, ORANGE)):
            ax.plot([lo, hi], [y + dy, y + dy], color=color, lw=1.4,
                    solid_capstyle="round")
            ax.plot(est, y + dy, "o", color=color, ms=4.5, mec="white",
                    mew=0.8, zorder=3)
    ax.set_xscale("log")
    ax.xaxis.set_minor_formatter(NullFormatter())
    ax.set_xticks([0.5, 1, 2, 4, 8])
    ax.set_xticklabels(["0.5", "1", "2", "4", "8"])
    ax.set_xlim(0.45, 9)
    ax.set_yticks(range(n))
    ax.set_yticklabels([s[0] for s in SUPICU][::-1])
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_ylim(-0.6, n + 0.4)
    ax.set_xlabel("Risk ratio, 90-day death (log scale)")
    ax.legend(handles=[plt.Line2D([], [], color=BLUE, marker="o", lw=1.4,
                                  label="B-fix"),
                       plt.Line2D([], [], color=ORANGE, marker="o", lw=1.4,
                                  label="CA-fix")],
              loc="upper right", fontsize=7.5)
    save(fig, "fig_supicu_sensitivity")


# ---------------------------------------------------------------- validity
def fig_validity():
    rec = json.loads((RES / "phase1_recovery.json").read_text(encoding="utf-8"))
    methods = [  # key, label, truth key
        ("unadjusted", "Unadjusted", "true_marginal_hr"),
        ("iptw", "IPTW", "true_marginal_hr"),
        ("psm", "Matching", "true_marginal_hr_matched"),
        ("adjusted_cox", "Adjusted Cox", "planted_conditional_hr"),
    ]
    fig = plt.figure(figsize=(7.2, 5.6))
    outer = fig.add_gridspec(2, 1, height_ratios=[1, 1.1], hspace=0.6)
    gs = outer[0].subgridspec(1, 4, wspace=0.35)
    low = outer[1].subgridspec(1, 2, wspace=0.95, width_ratios=[1, 1])
    for j, p in enumerate(rec["point"]):
        ax = fig.add_subplot(gs[0, j])
        m = len(methods)
        for i, (key, label, tkey) in enumerate(methods):
            y = m - 1 - i
            e = p[key]
            color = INK2 if key == "unadjusted" else BLUE
            ax.plot([e["lower"], e["upper"]], [y, y], color=color, lw=1.4,
                    solid_capstyle="round")
            ax.plot(e["hr"], y, "o", color=color, ms=4, mec="white", mew=0.7,
                    zorder=3)
            ax.plot(p[tkey], y, "|", color=ORANGE, ms=11, mew=2, zorder=4)
        ax.set_yticks(range(m))
        ax.set_yticklabels([x[1] for x in methods][::-1] if j == 0 else [])
        ax.tick_params(axis="y", length=0)
        ax.spines["left"].set_visible(False)
        ax.set_ylim(-0.6, m - 0.4)
        ax.grid(axis="x", color=GRID, lw=0.5)
        ax.set_axisbelow(True)
        ax.set_title(f"Planted HR {p['planted_conditional_hr']:g}",
                     fontsize=8, color=INK)
        ax.tick_params(axis="x", labelsize=7)
        if j == 0:
            panel_tag(ax, "a")
    fig.text(0.55, 0.535, "Estimated HR (95% CI); orange tick: the truth in "
             "the population each method estimates", ha="center", fontsize=7,
             color=INK2)

    # b: kappa against mimic-code (e2a_mimic_code.md)
    ax = fig.add_subplot(low[0, 0])
    kappa = [("Age 65 or over", 0.976), ("Creatinine, threshold 2", 1.0),
             ("Lactate, threshold 2", 0.82),
             ("Invasive ventilation, day 1", 0.715),
             ("Norepinephrine, day 1", 0.95)]
    for i, (name, k) in enumerate(kappa):
        y = len(kappa) - 1 - i
        ax.barh(y, k, height=0.55, color=BLUE)
        ax.text(k + 0.01, y, f"{k:.2f}", va="center", fontsize=7.5, color=INK)
    ax.set_yticks(range(len(kappa)))
    ax.set_yticklabels([k[0] for k in kappa][::-1])
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_xlim(0, 1.15)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_xlabel("Cohen's κ vs mimic-code (about 65,000 patients)")
    ax.grid(axis="x", color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    panel_tag(ax, "b")

    # c: fault injection (fault_injection_synthetic.md)
    ax = fig.add_subplot(low[0, 1])
    faults = [("Immortal time", -0.173), ("Look-ahead", 0.036),
              ("Time zero late", None), ("Arms swapped", None),
              ("Horizon changed", 0.036), ("Prevalent users", 0.036),
              ("Death censored", 0.036), ("Treatment as confounder", 0.036),
              ("Grace removed", -0.173), ("Wrong concept set", None)]
    for i, (name, bias) in enumerate(faults):
        y = len(faults) - 1 - i
        if bias is None:
            ax.text(0, y, "no estimate", ha="center", va="center",
                    fontsize=6.5, color=INK2, style="italic", zorder=5,
                    bbox=dict(facecolor="white", edgecolor="none", pad=0.5))
        else:
            ax.plot([0, bias], [y, y], color=BLUE, lw=1.4)
            ax.plot(bias, y, "o", color=BLUE, ms=4, mec="white", mew=0.7)
    ax.axvline(0, color=INK2, lw=0.6)
    ax.set_yticks(range(len(faults)))
    ax.set_yticklabels([f[0] for f in faults][::-1])
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_xlim(-0.25, 0.25)
    ax.set_ylim(-0.8, len(faults) - 0.4)
    ax.set_xlabel("Bias if not caught (log HR)")
    ax.set_title("Caught by the audit: 10 of 10", loc="left", fontsize=8,
                 color=INK)
    panel_tag(ax, "c")
    save(fig, "fig_validity")


# ---------------------------------------------------------------- reference
def fig_reference():
    props = [  # e3_reference_agreement.md
        ("Arms kept", 12, 12), ("Comparator", 12, 12),
        ("Outcome horizon", 12, 12), ("Causal contrast", 12, 12),
        ("Estimand", 12, 12), ("Outcome end event", 11, 12),
        ("Grace period", 5, 12),
        ("Criterion category\n(per criterion)", 183, 188),
    ]
    f1 = [("Treatment components, lenient", 82), ("Confounders, lenient", 71),
          ("Concepts, lenient names", 67), ("Concepts, name + domain", 44),
          ("Concepts, as compiled", 33), ("Concepts, strict", 2)]
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 2.9),
                               gridspec_kw={"wspace": 0.85})
    for i, (name, k, n) in enumerate(props):
        y = len(props) - 1 - i
        lo, hi = clopper_pearson(k, n)
        a.plot([lo * 100, hi * 100], [y, y], color=BLUE, lw=1.6,
               solid_capstyle="round")
        a.plot(k / n * 100, y, "o", color=BLUE, ms=5, mec="white", mew=0.8,
               zorder=3)
        a.text(104, y, f"{k}/{n}", va="center", fontsize=7.5, color=INK)
    a.set_yticks(range(len(props)))
    a.set_yticklabels([p[0] for p in props][::-1])
    a.set_xlim(0, 115)
    a.set_xlabel("Same as the reference protocol, % (exact 95% CI)")
    a.set_title("Design elements, 12 core trials", loc="left", fontsize=8.5)
    for i, (name, v) in enumerate(f1):
        y = len(f1) - 1 - i
        b.barh(y, v, height=0.55, color=BLUE)
        b.text(v + 1.5, y, f"{v}%", va="center", fontsize=7.5, color=INK)
    b.set_yticks(range(len(f1)))
    b.set_yticklabels([x[0] for x in f1][::-1])
    b.set_xlim(0, 100)
    b.set_xlabel("F1 against the reference, %")
    b.set_title("Matched items", loc="left", fontsize=8.5)
    for ax, tag in ((a, "a"), (b, "b")):
        ax.tick_params(axis="y", length=0)
        ax.spines["left"].set_visible(False)
        ax.grid(axis="x", color=GRID, lw=0.5)
        ax.set_axisbelow(True)
        panel_tag(ax, tag)
    save(fig, "fig_reference")


def fig_concepts_radar():
    """Part B, Trialist concepts against the gold: three pre-registered models
    (partB_exit-H100-final.json; SCORING items 42, 43)."""
    r = json.loads((RES / "partB_exit-H100-final.json").read_text("utf-8"))["arms"]
    axes = [("Strict\nprecision", "strict", "precision"),
            ("Strict\nrecall", "strict", "recall"),
            ("Strict F1\n(primary)", "strict", "f1"),
            ("Relaxed\nprecision", "relaxed", "precision"),
            ("Relaxed\nrecall", "relaxed", "recall"),
            ("Relaxed F1", "relaxed", "f1"),
            ("Value\naccuracy", "secondary", "value_accuracy"),
            ("Time\naccuracy", "secondary", "time_accuracy")]
    arms = [("qwen3_32b", "qwen3:32b (pipeline)", BLUE, "-", "o"),
            ("alibayram_medgemma_27b", "medgemma:27b", ORANGE, "--", "s"),
            ("gpt-oss_20b", "gpt-oss:20b", AQUA, ":", "^")]
    n = len(axes)
    ang = [2 * math.pi * i / n for i in range(n)] + [0]
    fig = plt.figure(figsize=(4.6, 4.2))
    ax = fig.add_subplot(projection="polar")
    ax.set_theta_offset(math.pi / 2)
    ax.set_theta_direction(-1)
    for key, label, col, ls, mk in arms:
        v = [100 * r[key][g][m] for _, g, m in axes]
        v += v[:1]
        ax.plot(ang, v, color=col, lw=2, ls=ls, marker=mk, ms=5, mec="white",
                mew=0.8, label=label, zorder=3)
        ax.fill(ang, v, color=col, alpha=0.06)
    ax.set_xticks(ang[:-1])
    ax.set_xticklabels([a[0] for a in axes], fontsize=7.5)
    ax.tick_params(axis="x", pad=8)
    ax.set_ylim(0, 100)
    ax.set_yticks([25, 50, 75, 100])
    ax.set_yticklabels(["25", "50", "75", "100%"], fontsize=6.5, color=INK2)
    ax.set_rlabel_position(180 / n)
    ax.grid(color=GRID, lw=0.6)
    ax.spines["polar"].set_color(GRID)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=3,
              fontsize=7.5, handlelength=2.6)
    save(fig, "fig_concepts_radar")


def fig_elements():
    """Part C, drafted TTE elements against the gold (partC_exit-H100-final.json;
    SCORING item 45). Eligibility relaxed is exploratory."""
    r = json.loads((RES / "partC_exit-H100-final.json").read_text("utf-8"))["arms"]
    q = r["qwen3_32b"]["counts"]
    rows = [("Causal contrast", "causal_contrast"), ("Assignment (origin)", "assignment"),
            ("Analysis plan (origin)", "analysis_plan"), ("Time zero\u2020", "time_zero"),
            ("Follow-up", "follow_up"),
            ("Primary outcome", "outcomes"), ("Treatment arms", "treatment_strategies"),
            ("Eligibility, strict", "eligibility"),
            ("Eligibility, relaxed*", "eligibility_relaxed")]
    lev = [("correct", "Correct", BLUE, None), ("partly", "Partly correct", "#9cc5f2", None),
           ("wrong", "Wrong", "#c9c9c9", None)]
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.4, 3.0),
                               gridspec_kw={"wspace": 0.95, "width_ratios": [1.5, 1]})
    for i, (_, key) in enumerate(rows):
        y = len(rows) - 1 - i
        left = 0
        for lv, _, col, hatch in lev:
            v = q[key].get(lv, 0)
            if v:
                a.barh(y, v, left=left, height=0.62, color=col, hatch=hatch,
                       edgecolor="white" if hatch is None else INK2, lw=1.2 if hatch is None
                       else 0.5)
                a.text(left + v / 2, y, str(v), ha="center", va="center", fontsize=7,
                       color="white" if lv == "correct" else INK)
                left += v
    a.set_yticks(range(len(rows)))
    a.set_yticklabels([x[0] for x in rows][::-1])
    a.set_xlim(0, 10)
    a.set_xticks(range(0, 11, 2))
    a.set_xlabel("Trials (of 10), qwen3:32b")
    a.set_title("Each element against the gold", loc="left", fontsize=8.5)
    a.legend(handles=[Patch(facecolor=c, edgecolor=INK2 if h else c, hatch=h, label=n)
                      for _, n, c, h in lev], loc="upper center",
             bbox_to_anchor=(0.45, -0.2), ncol=4, fontsize=7, handlelength=1.2)
    models = [("qwen3_32b", "qwen3:32b"), ("alibayram_medgemma_27b", "medgemma:27b"),
              ("gpt-oss_20b", "gpt-oss:20b")]

    def share(arm, key):
        k = n = 0
        for v in r[arm]["per_trial"].values():
            x, y = v[key][1].split()[0].split("/")
            k, n = k + int(x), n + int(y)
        return k, n
    for i, (arm, _) in enumerate(models):
        y = len(models) - 1 - i
        for key, col, mk, dy in (("eligibility", BLUE, "o", 0.13),
                                 ("eligibility_relaxed", ORANGE, "s", -0.13)):
            k, n = share(arm, key)
            lo, hi = clopper_pearson(k, n)
            b.plot([lo * 100, hi * 100], [y + dy] * 2, color=col, lw=1.4,
                   solid_capstyle="round")
            b.plot(k / n * 100, y + dy, mk, color=col, ms=5, mec="white", mew=0.8,
                   zorder=3)
            b.text(hi * 100 + 2, y + dy, f"{k}/{n}", va="center", fontsize=7, color=INK)
    b.set_yticks(range(len(models)))
    b.set_yticklabels([m[1] for m in models][::-1])
    b.set_xlim(0, 80)
    b.set_ylim(-0.6, len(models) - 0.4)
    b.set_xlabel("Eligibility criteria right, % (exact 95% CI)")
    b.set_title("Criteria, by model", loc="left", fontsize=8.5)
    b.legend(handles=[plt.Line2D([], [], color=BLUE, marker="o", lw=1.4, label="Strict"),
                      plt.Line2D([], [], color=ORANGE, marker="s", lw=1.4,
                                 label="Relaxed*")],
             loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2, fontsize=7)
    for ax, tag in ((a, "a"), (b, "b")):
        ax.tick_params(axis="y", length=0)
        ax.spines["left"].set_visible(False)
        ax.grid(axis="x", color=GRID, lw=0.5)
        ax.set_axisbelow(True)
        panel_tag(ax, tag)
    save(fig, "fig_elements")


def fig_concept_map():
    """Concept map of the framework: what each part does and how the parts connect
    (no data; drawn from the paper's own description, Sections 3-5)."""
    from matplotlib.patches import FancyBboxPatch

    LBLUE, LGREY, LAQUA = "#dcebfb", "#f2f2f2", "#d4f3ec"
    fig, ax = plt.subplots(figsize=(7.2, 4.9))
    ax.set_xlim(0, 100)
    ax.set_ylim(-1, 66)
    ax.axis("off")
    box = {}

    def region(x0, y0, x1, y1, color, title, note):
        ax.add_patch(FancyBboxPatch((x0, y0), x1 - x0, y1 - y0,
                                    boxstyle="round,pad=0,rounding_size=1.5", fc="none",
                                    ec=color, lw=0.9, ls=(0, (4, 2))))
        ax.text(x0 + 1.2, y1 - 1.2, title, ha="left", va="top", fontsize=7.2, color=color,
                fontweight="bold")
        ax.text(x0 + 1.2, y0 + 1.0, note, ha="left", va="bottom", fontsize=6.2, color=INK2,
                style="italic", linespacing=1.15)

    def node(key, x, y, w, h, title, sub, fc, ec, bold=False):
        ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h,
                                    boxstyle="round,pad=0,rounding_size=1.0",
                                    fc=fc, ec=ec, lw=1.6 if bold else 0.8, zorder=3))
        ax.text(x, y + (1.3 if sub else 0), title, ha="center", va="center", fontsize=7.4,
                fontweight="bold", color=INK, zorder=4)
        if sub:
            ax.text(x, y - 1.5, sub, ha="center", va="center", fontsize=6.3, color=INK,
                    zorder=4, linespacing=1.1)
        box[key] = (x, y, w, h)

    def side(key, where):
        x, y, w, h = box[key]
        return {"l": (x - w / 2, y), "r": (x + w / 2, y), "t": (x, y + h / 2),
                "b": (x, y - h / 2)}[where]

    def edge(a, b, label="", dashed=False, lx=0.0, ly=0.0, rad=0.0, ha="center"):
        ax.annotate("", xy=b, xytext=a, zorder=2,
                    arrowprops={"arrowstyle": "-|>", "color": INK2, "lw": 0.8,
                                "ls": (0, (3, 2)) if dashed else "-", "mutation_scale": 7,
                                "shrinkA": 1, "shrinkB": 1,
                                "connectionstyle": f"arc3,rad={rad}"})
        if label:
            ax.text((a[0] + b[0]) / 2 + lx, (a[1] + b[1]) / 2 + ly, label, ha=ha, va="center",
                    fontsize=6.1, color=INK2, zorder=5,
                    bbox={"fc": "white", "ec": "none", "pad": 0.6})

    region(1, 20, 30, 51, BLUE, "LLM side: language only",
           "never writes SQL, gives a concept ID,\ncomputes a number or routes the work")
    region(63, 3, 99, 58, INK2, "Data side: patient rows stay here",
           "only suppressed counts leave")
    node("rules", 15.5, 60, 27, 7, "Rule books (skills)", "versioned, frozen by git tag",
         LGREY, INK2)
    node("sup", 46, 60, 27, 7, "Supervisor", "routes every step, records why", LGREY, INK2)
    node("tri", 15.5, 42, 25, 8, "Trialist", "drafts P from the trial's\nregistry record",
         LBLUE, BLUE)
    node("cli", 15.5, 29.5, 25, 8, "Clinician",
         "confounders and surrogates\nfrom result-blind literature", LBLUE, BLUE)
    node("P", 46, 37, 26, 9, "Target-trial protocol P", "8 typed elements,\nversioned and hashed",
         "white", INK, bold=True)
    node("mem", 46, 24.5, 22, 6.5, "Memory", "checkpoints of every version", LGREY, INK2)
    node("inf", 81, 50.5, 32, 7, "Informatician", "vocabulary concepts; criteria to SQL",
         LGREY, INK2)
    node("aud", 81, 40.5, 32, 7, "Protocol Auditor", "deterministic design checks", LGREY, INK2)
    node("gate", 81, 30, 32, 8, "Data Support Gate", "green / amber / red;\nno outcome by arm (S8)",
         LGREY, INK2)
    node("stat", 81, 19.5, 32, 7, "Statistician", "balance, estimate, sensitivity", LGREY, INK2)
    node("db", 81, 9.5, 32, 7, "OMOP CDM database", "MIMIC-IV 3.1", LGREY, INK2)
    node("dec", 40, 12.5, 27, 7.5, "Decision \u03b4", "emulate, or refuse with a reason",
         LAQUA, AQUA)
    node("est", 46, 2.5, 26, 6.5, "Estimate", "RCT compared only after unblinding", LAQUA, AQUA)
    node("led", 14, 2.5, 24, 6.5, "Trial ledger", "every trial's path and reason", LAQUA, AQUA)

    edge(side("rules", "r"), side("sup", "l"), "rules")
    edge(side("sup", "b"), side("P", "t"), "routes", dashed=True, lx=3.5, ly=4.5)
    edge(side("tri", "r"), (33, 39), "drafts", ly=1.6)
    edge(side("cli", "r"), (33, 35), "proposes", ly=-1.8)
    edge(side("P", "b"), side("mem", "t"), "")
    edge((59, 39), side("inf", "l"), "criteria, arms, outcomes", lx=1.5, ly=3.2, ha="right")
    edge(side("inf", "b"), side("aud", "t"), "compiled cohort", lx=8)
    edge(side("aud", "l"), (59, 36), "fails: redesign or stop", dashed=True, lx=-2.4, ly=-3.0,
         ha="left")
    edge(side("aud", "b"), side("gate", "t"), "passes", lx=5)
    edge(side("gate", "b"), side("stat", "t"), "green or amber", lx=8)
    edge(side("db", "t"), side("stat", "b"), "rows", lx=4)
    edge(side("gate", "l"), (53.5, 15), "red: refuse", lx=0.3, ly=2.2, ha="left")
    edge(side("stat", "l"), (59, 4.5), "estimate", lx=-3.2)
    edge(side("dec", "b"), (43, 5.75), "emulate", lx=-4.5)
    edge(side("dec", "l"), (19, 5.75), "reason recorded", lx=-4, ly=1.2)
    edge(side("est", "l"), side("led", "r"), "")
    save(fig, "fig_concept_map")


def fig_capabilities():
    """Eight capabilities of the framework, each with its evidence from the paper.
    Drawings are schematic; the numbers are the scored results cited in Section 7."""
    from matplotlib.patches import Circle, FancyBboxPatch, Rectangle

    tints = {BLUE: "#dcebfb", ORANGE: "#fde3d5", AQUA: "#d4f3ec", VIOLET: "#e4defa"}
    cards = [
        ("Data Support Gate", BLUE, "gate", "Refused 6/6 non-emulable\nheld-out trials (baseline)"),
        (
            "Protocol Auditor",
            BLUE,
            "audit",
            "Deterministic design checks:\n10/10 planted faults caught",
        ),
        (
            "Criteria to SQL",
            BLUE,
            "sql",
            "No LLM writes SQL; agrees with\nvalidated definitions (\u03ba \u2265 0.72)",
        ),
        (
            "Knowledge Grounding",
            ORANGE,
            "lit",
            "Confounders from literature\npublished before the trial ended",
        ),
        (
            "Handling Bias",
            ORANGE,
            "bias",
            "Clone-censor-weight recovers\n1.03 for a true HR of 1.00",
        ),
        (
            "Feasibility and Size",
            ORANGE,
            "size",
            "Events needed (Schoenfeld) vs\navailable; S8 minimum",
        ),
        (
            "Blinding and Privacy",
            AQUA,
            "wall",
            "Patient rows never reach an LLM;\noutcomes hidden until analysis",
        ),
        (
            "Traceability",
            AQUA,
            "ledger",
            "Frozen versions, identical\nreplicates, every trial reported",
        ),
    ]
    fig, ax = plt.subplots(figsize=(7.2, 4.0))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 56)
    ax.axis("off")
    W, H = 23, 25

    def draw(kind, cx, cy, col):
        g = INK2
        if kind == "gate":
            ax.add_patch(
                FancyBboxPatch(
                    (cx - 3, cy - 7),
                    6,
                    14,
                    boxstyle="round,pad=0,rounding_size=1",
                    fc="white",
                    ec=g,
                    lw=0.8,
                )
            )
            for k, c in enumerate(("#d93025", "#f2a600", "#008a17")):
                ax.add_patch(Circle((cx, cy + 4.3 - 4.3 * k), 1.6, fc=c, ec="none"))
        elif kind == "audit":
            for k in range(3):
                y = cy + 4 - 4 * k
                ax.add_patch(Rectangle((cx - 7, y - 1.2), 2.4, 2.4, fc="white", ec=g, lw=0.8))
                ax.plot(
                    [cx - 6.5, cx - 5.9, cx - 4.7], [y, y - 0.9, y + 1.0], color="#008a17", lw=1.2
                )
                ax.plot([cx - 3, cx + 7], [y, y], color=g, lw=1.4)
        elif kind == "sql":
            for k, t in enumerate(("text", "atoms", "SQL")):
                x = cx - 8 + 8 * k
                ax.add_patch(
                    FancyBboxPatch(
                        (x - 3, cy - 2),
                        6,
                        4,
                        boxstyle="round,pad=0,rounding_size=0.8",
                        fc="white",
                        ec=col if k == 2 else g,
                        lw=0.8,
                    )
                )
                ax.text(x, cy, t, ha="center", va="center", fontsize=5.8, color=INK)
                if k < 2:
                    ax.annotate(
                        "",
                        xy=(x + 4.9, cy),
                        xytext=(x + 3.1, cy),
                        arrowprops={
                            "arrowstyle": "-|>",
                            "color": g,
                            "lw": 0.7,
                            "mutation_scale": 8,
                            "shrinkA": 0,
                            "shrinkB": 0,
                        },
                    )
        elif kind == "lit":
            for k in range(3):
                x = cx - 7 + 4.5 * k
                ax.add_patch(Rectangle((x, cy - 4), 3.4, 8, fc="white", ec=g, lw=0.8))
                for j in range(3):
                    ax.plot([x + 0.6, x + 2.8], [cy + 2 - 2 * j] * 2, color=GRID, lw=1)
            ax.plot([cx + 6.3, cx + 6.3], [cy - 6, cy + 6], color=col, lw=1.2, ls=(0, (2, 1.5)))
            ax.text(cx + 7, cy + 5, "cut-off", fontsize=5.4, color=INK2, va="center")
        elif kind == "bias":
            ax.plot([cx - 9, cx + 9], [cy, cy], color=g, lw=1)
            ax.plot([cx - 5, cx - 5], [cy - 2.2, cy + 2.2], color=INK, lw=1.2)
            ax.text(cx - 5, cy + 3.4, "time zero", ha="center", fontsize=5.4, color=INK)
            ax.add_patch(Rectangle((cx - 5, cy - 1), 5, 2, fc=tints[col], ec=col, lw=0.6))
            ax.text(cx - 2.5, cy - 3.2, "grace", ha="center", fontsize=5.4, color=INK)
            ax.plot([cx + 3, cx + 8], [cy + 3, cy + 3], color=BLUE, lw=1.3)
            ax.plot([cx + 3, cx + 6], [cy - 3, cy - 3], color=ORANGE, lw=1.3)
            ax.text(cx + 6.4, cy - 3, "\u00d7", fontsize=7, color=ORANGE, va="center")
            ax.plot([cx, cx + 3], [cy, cy + 3], color=BLUE, lw=0.8)
            ax.plot([cx, cx + 3], [cy, cy - 3], color=ORANGE, lw=0.8)
        elif kind == "size":
            ax.add_patch(Rectangle((cx - 6, cy - 5), 4, 9, fc=tints[col], ec=col, lw=0.8))
            ax.add_patch(Rectangle((cx + 1, cy - 5), 4, 6, fc="white", ec=g, lw=0.8))
            ax.plot([cx - 8, cx + 8], [cy + 2, cy + 2], color=INK, lw=0.9, ls=(0, (3, 1.5)))
            ax.text(cx - 4, cy - 6.6, "needed", ha="center", fontsize=5.4, color=INK)
            ax.text(cx + 3, cy - 6.6, "available", ha="center", fontsize=5.4, color=INK)
        elif kind == "wall":
            ax.add_patch(
                FancyBboxPatch(
                    (cx - 9, cy - 3),
                    6.5,
                    6,
                    boxstyle="round,pad=0,rounding_size=0.8",
                    fc="#dcebfb",
                    ec=BLUE,
                    lw=0.8,
                )
            )
            ax.text(cx - 5.75, cy, "LLM", ha="center", va="center", fontsize=5.8, color=INK)
            ax.add_patch(Rectangle((cx - 1, cy - 5), 2, 10, fc=INK2, ec="none"))
            ax.add_patch(
                FancyBboxPatch(
                    (cx + 2.5, cy - 3),
                    6.5,
                    6,
                    boxstyle="round,pad=0,rounding_size=0.8",
                    fc=LIGHT,
                    ec=g,
                    lw=0.8,
                )
            )
            ax.text(cx + 5.75, cy, "data", ha="center", va="center", fontsize=5.8, color=INK)
        elif kind == "ledger":
            for k in range(4):
                y = cy + 4.5 - 3 * k
                ax.plot([cx - 8, cx + 2], [y, y], color=g, lw=1.2)
                c = ("#008a17", "#d93025", "#f2a600", "#008a17")[k]
                ax.add_patch(Circle((cx + 5, y), 1.0, fc=c, ec="none"))

    LIGHT = "#f2f2f2"
    for i, (title, col, kind, text) in enumerate(cards):
        r, c = divmod(i, 4)
        x0, y0 = 1.5 + c * 24.8, 29.5 - r * 28.5
        ax.add_patch(
            FancyBboxPatch(
                (x0, y0),
                W,
                H,
                boxstyle="round,pad=0,rounding_size=1.2",
                fc="white",
                ec=INK2,
                lw=0.8,
            )
        )
        ax.add_patch(
            FancyBboxPatch(
                (x0 + 1.5, y0 + H - 5),
                W - 3,
                3.8,
                boxstyle="round,pad=0,rounding_size=0.8",
                fc=tints[col],
                ec="none",
            )
        )
        ax.text(
            x0 + W / 2,
            y0 + H - 3.1,
            title,
            ha="center",
            va="center",
            fontsize=6.9,
            fontweight="bold",
            color=INK,
        )
        draw(kind, x0 + W / 2, y0 + 12.5, col)
        ax.text(
            x0 + W / 2,
            y0 + 3.4,
            text,
            ha="center",
            va="center",
            fontsize=5.7,
            color=INK,
            linespacing=1.15,
        )
    save(fig, "fig_capabilities")


def fig_knowledge_graph():
    """A knowledge graph of the 10 gold-annotated trials (eval/gold/<NCT>.gold.json): each trial
    linked to the concepts in its criteria and arms. Only concepts shared by two or more trials
    are drawn; each trial's own concepts are counted in its label. An illustration drawn from the
    annotation, not a component of the pipeline."""
    from collections import defaultdict

    short = {"NCT00475852": "ASCEND-HF", "NCT00953303": "COPE-ADHF",
             "NCT01223690": "Clarithromycin, sepsis", "NCT01560650": "CRRT, cardiac surgery",
             "NCT02856698": "MIMO", "NCT03258684": "HYVCTTSSS",
             "NCT03592693": "Athens HAT", "NCT03872011": "Lyu et al. (HAT)",
             "NCT04134403": "STASIS", "NCT06091982": "CSA-AKI cohort"}
    links: dict[str, dict[str, str]] = {}
    domain: dict[str, str] = {}
    for f in sorted((ROOT / "eval" / "gold").glob("NCT*.gold.json")):
        g = json.loads(f.read_text("utf-8"))
        own: dict[str, str] = {}
        for cr in g["criteria"]:
            for a in cr.get("atoms") or []:
                for k in a.get("concepts") or []:
                    n = k["name"].lower()
                    own.setdefault(n, "criterion")
                    domain[n] = k["domain"]
        for arm in g["treatment_strategies"]:
            for comp in arm.get("components") or []:
                if comp.get("concept"):
                    n = comp["concept"]["name"].lower()
                    own[n] = "arm"
                    domain[n] = comp["concept"].get("domain") or "Drug"
        links[g["nct_id"]] = own
    count = defaultdict(int)
    for own in links.values():
        for n in own:
            count[n] += 1
    shared = [n for n in count if count[n] > 1]
    order = ["Demographic", "Condition", "Drug", "Procedure", "Visit", "Observation", "Measurement"]
    shared.sort(key=lambda n: (order.index(domain[n]) if domain[n] in order else 9, -count[n], n))
    colour = {"Demographic": INK2, "Condition": ORANGE, "Drug": BLUE, "Procedure": AQUA,
              "Visit": VIOLET, "Observation": MAGENTA, "Measurement": YELLOW}
    trials = sorted(links, key=lambda t: short[t])
    fig, ax = plt.subplots(figsize=(7.2, 5.6))
    ax.set_xlim(0, 100)
    ax.set_ylim(-2, 102)
    ax.axis("off")
    ty = {t: 96 - i * (92 / (len(trials) - 1)) for i, t in enumerate(trials)}
    cy = {n: 98 - i * (96 / (len(shared) - 1)) for i, n in enumerate(shared)}
    xt, xc = 30, 68
    for t in trials:
        for n, role in links[t].items():
            if n in cy:
                ax.annotate("", xy=(xc - 1.2, cy[n]), xytext=(xt + 1.2, ty[t]),
                            arrowprops={"arrowstyle": "-", "color": colour.get(domain[n], INK2),
                                        "lw": 0.9, "alpha": 0.55,
                                        "ls": "-" if role == "criterion" else (0, (3, 2)),
                                        "connectionstyle": "arc3,rad=0.0"})
    for t in trials:
        ax.scatter([xt], [ty[t]], s=70, color="#2a9d4a", ec="white", lw=1, zorder=3)
        n_own = sum(1 for n in links[t] if n not in cy)
        ax.text(xt - 2.2, ty[t] + 0.9, short[t], ha="right", va="center", fontsize=7, color=INK,
                fontweight="bold")
        ax.text(xt - 2.2, ty[t] - 2.0, f"{t}  \u00b7  +{n_own} own concepts", ha="right",
                va="center", fontsize=5.6, color=INK2)
    for n in shared:
        ax.scatter([xc], [cy[n]], s=20 + 22 * count[n], color=colour.get(domain[n], INK2),
                   ec="white", lw=0.8, zorder=3)
        ax.text(xc + 2.2, cy[n], f"{n}  ({count[n]})", ha="left", va="center", fontsize=6.4,
                color=INK)
    ax.text(xt, 101.5, "Trials", ha="center", fontsize=7.5, fontweight="bold", color=INK)
    ax.text(xc, 101.5, "Shared concepts (trials)", ha="left", fontsize=7.5, fontweight="bold",
            color=INK)
    used = [d for d in order if any(domain[n] == d for n in shared)]
    handles = [plt.Line2D([], [], marker="o", ls="", color=colour[d], label=d) for d in used]
    handles += [plt.Line2D([], [], color=INK2, lw=1, label="in a criterion"),
                plt.Line2D([], [], color=INK2, lw=1, ls=(0, (3, 2)), label="in a treatment arm")]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.0), ncol=4,
              fontsize=6.3, handletextpad=0.4, columnspacing=1.2)
    save(fig, "fig_knowledge_graph")


AGENT_OF = {
    "start": "Start",
    "draft": "Trialist",
    "repair": "Repair (rules)",
    "clinician": "Clinician",
    "balance_advice": "Clinician",
    "design_review": "Review",
    "concept_review": "Review",
    "gate_review": "Review",
    "signoff": "Review",
    "propose_concepts": "Informatician",
    "compile": "Informatician",
    "audit": "Protocol Auditor",
    "gate": "Data Support Gate",
    "balance": "Statistician",
    "analyze": "Statistician",
    "report": "Report",
    "end": "End",
}
AGENT_ORDER = [
    "Start",
    "Trialist",
    "Repair (rules)",
    "Clinician",
    "Review",
    "Informatician",
    "Protocol Auditor",
    "Data Support Gate",
    "Statistician",
    "Report",
    "End",
]
AGENT_COLOUR = {
    "Start": "#9a9a9a",
    "Trialist": "#e8615a",
    "Repair (rules)": "#b07cc6",
    "Clinician": ORANGE,
    "Review": "#8a8a8a",
    "Informatician": "#7cb342",
    "Protocol Auditor": VIOLET,
    "Data Support Gate": AQUA,
    "Statistician": "#2b2b2b",
    "Report": BLUE,
    "End": "#9a9a9a",
}
RUN_TITLE = {
    "mimic-autonomous-2": "Core set, autonomous",
    "mimic-secondary": "Core set, rule book",
    "mimic-breadth-v1": "Held-out, B",
    "mimic-breadth-v2": "Held-out, CA",
    "mimic-breadth-v1.1": "Held-out, B-fix",
    "mimic-breadth-v2.1": "Held-out, CA-fix",
}


def _sankey(ax, flows, title, n_trials, labels=True):
    """Two-column Sankey: each band is one hand-off the Supervisor routed (agent before ->
    agent after), its width proportional to the number of such routes."""
    import numpy as np
    from matplotlib.patches import PathPatch, Rectangle
    from matplotlib.path import Path as MPath

    total = sum(flows.values())
    gap = 0.012
    left = [a for a in AGENT_ORDER if any(k[0] == a for k in flows)]
    right = [a for a in AGENT_ORDER if any(k[1] == a for k in flows)]
    out_n = {a: sum(v for k, v in flows.items() if k[0] == a) for a in left}
    in_n = {a: sum(v for k, v in flows.items() if k[1] == a) for a in right}
    scale_l = (1 - gap * (len(left) - 1)) / total
    scale_r = (1 - gap * (len(right) - 1)) / total
    top_l, y = {}, 1.0
    for a in left:
        top_l[a] = y
        y -= out_n[a] * scale_l + gap
    top_r, y = {}, 1.0
    for a in right:
        top_r[a] = y
        y -= in_n[a] * scale_r + gap
    xl, xr, w = 0.0, 1.0, 0.035
    cur_l, cur_r = dict(top_l), dict(top_r)
    order = sorted(flows, key=lambda k: (AGENT_ORDER.index(k[0]), AGENT_ORDER.index(k[1])))
    for k in order:
        v = flows[k]
        h_l, h_r = v * scale_l, v * scale_r
        y0a, y0b = cur_l[k[0]], cur_l[k[0]] - h_l
        y1a, y1b = cur_r[k[1]], cur_r[k[1]] - h_r
        cur_l[k[0]] -= h_l
        cur_r[k[1]] -= h_r
        x0, x1 = xl + w, xr - w
        xm = (x0 + x1) / 2
        verts = [
            (x0, y0a),
            (xm, y0a),
            (xm, y1a),
            (x1, y1a),
            (x1, y1b),
            (xm, y1b),
            (xm, y0b),
            (x0, y0b),
            (x0, y0a),
        ]
        codes = [
            MPath.MOVETO,
            MPath.CURVE4,
            MPath.CURVE4,
            MPath.CURVE4,
            MPath.LINETO,
            MPath.CURVE4,
            MPath.CURVE4,
            MPath.CURVE4,
            MPath.CLOSEPOLY,
        ]
        ax.add_patch(
            PathPatch(MPath(verts, codes), fc=AGENT_COLOUR[k[0]], ec="none", alpha=0.38, zorder=1)
        )
    for side, tops, n, scale, x, ha in (
        ("l", top_l, out_n, scale_l, xl, "left"),
        ("r", top_r, in_n, scale_r, xr - w, "right"),
    ):
        for a, t in tops.items():
            h = n[a] * scale
            ax.add_patch(
                Rectangle((x, t - h), w, h, fc=AGENT_COLOUR[a], ec="white", lw=0.4, zorder=2)
            )
            if labels and h > 0.012:
                tx = x + w + 0.012 if side == "l" else x - 0.012
                ax.text(
                    tx,
                    t - h / 2,
                    a,
                    ha=ha,
                    va="center",
                    fontsize=5.3,
                    color=INK,
                    zorder=3,
                    bbox={"fc": "white", "ec": "none", "alpha": 0.75, "pad": 0.6},
                )
    ax.set_xlim(-0.01, 1.01)
    ax.set_ylim(-0.02, 1.02)
    ax.axis("off")
    ax.set_title(f"{title}\n{n_trials} trials, {total} routes", fontsize=7.2, color=INK, pad=3)
    del np


def fig_agent_flow():
    """Supplementary figure: the Supervisor's routes in the six scored runs, as hand-offs
    between agents (eval/results/flows_export.json, exported on Hellbender by
    eval/export_flows.py). Every route is recorded with its reason; none is inferred."""
    from collections import Counter

    d = json.loads((RES / "flows_export.json").read_text("utf-8"))
    fig, axes = plt.subplots(2, 3, figsize=(7.2, 6.4))
    for ax, run in zip(axes.flat, RUN_TITLE, strict=True):
        trials = d["runs"][run]
        flows = Counter()
        for t in trials.values():
            for r in t["routes"]:
                a, b = AGENT_OF[r["after"]], AGENT_OF[r["to"]]
                flows[(a, b)] += 1
        _sankey(ax, flows, RUN_TITLE[run], len(trials))
    fig.subplots_adjust(wspace=0.12, hspace=0.18)
    save(fig, "fig_agent_flow")


CASES = [
    (
        "RSI, CA (pipeline v2)",
        "Emulated; agrees with the trial",
        GREEN,
        [
            (
                "Trialist",
                "Drafts the protocol from the registry: 3 inclusion and 10 exclusion "
                "criteria; ketamine vs etomidate; 28-day in-hospital death.",
            ),
            (
                "Repair (rules)",
                "6 fixed-rule repairs: arms matched to the contrast, 24 h grace, "
                "new-user exclusions for both drugs. Flags the active comparator.",
            ),
            ("Clinician", "Proposes 20 confounders from the result-blind literature (17 cited)."),
            (
                "Informatician",
                "20 concepts approved, 18 unmappable ('critically ill', 'planned "
                "operator'). 4 criteria compiled, 9 not, 2 not emulable.",
            ),
            ("Protocol Auditor", "All 10 checks pass."),
            (
                "Data Support Gate",
                "Amber: concepts, criteria, data quality, feasibility. 319 vs 150 "
                "patients, 105 events pooled. Accepted by rule.",
            ),
            (
                "Clinician",
                "Balance flags 15 confounders; advice: 2 changes, so design review, "
                "recompile, audit and gate run again. Round 2: keep.",
            ),
            (
                "Statistician",
                "IPTW, multiple imputation, Crump trimming; max SMD 0.08 after "
                "weighting. HR 0.95 (0.57 to 1.57).",
            ),
            (
                "Concordance",
                "RD \u22122.2 pts (\u221211.8 to 7.5) vs trial \u22120.8 "
                "(\u22124.5 to 2.9): agrees on all four measures, and again under "
                "multiple imputation.",
            ),
        ],
    ),
    (
        "BICARICU-2, B-fix (v1.1)",
        "Stopped at the audit; correct refusal",
        BLUE,
        [
            (
                "Trialist",
                "Drafts the protocol: bicarbonate vs control in severe acidaemia with "
                "kidney injury; 90-day death.",
            ),
            (
                "Repair (rules)",
                "3 repairs: 24 h grace; the KDIGO stage value removed (not "
                "compilable); new-user exclusion for bicarbonate.",
            ),
            ("Clinician", "Proposes 20 confounders (10 cited)."),
            (
                "Informatician",
                "21 concepts approved, 24 unmappable. The name rule maps 'pH' to a "
                "phosphate measurement: a real error. 6 criteria compiled.",
            ),
            (
                "Protocol Auditor",
                "Fails A-c: 6% of indexed patients had bicarbonate in the 7 days "
                "before time zero, so time zero falls after treatment start.",
            ),
            (
                "Supervisor",
                "A failed audit stops the autonomous run before the gate. No data "
                "analysed, no estimate.",
            ),
            (
                "Concordance",
                "Labelled not emulable by the clinician: a correct refusal with a named reason.",
            ),
        ],
    ),
    (
        "BICARICU-2, CA (pipeline v2)",
        "Passed; agrees only by a wide interval",
        ORANGE,
        [
            ("Trialist", "The same draft and the same 3 repairs."),
            (
                "Informatician",
                "19 approved, 26 unmappable; 5 criteria compiled. pH, PaCO2, AKI "
                "stage and SOFA are not applied, so the cohort is wider.",
            ),
            ("Protocol Auditor", "All 10 checks pass."),
            (
                "Data Support Gate",
                "Amber: 1,024 eligible vs 640 enrolled; 168 vs 856 patients, "
                "353 events pooled. Accepted by rule.",
            ),
            (
                "Clinician",
                "Balance flags 5 confounders; advice: keep all. A replacement for "
                "systolic pressure (63% missing) is refused: no substitute named.",
            ),
            (
                "Statistician",
                "Clone-censor-weight, multiple imputation; residual imbalance (SMD "
                "0.10). HR 1.91 (1.10 to 3.31).",
            ),
            (
                "Concordance",
                "RD +23.6 pts (\u22123.0 to 50.1) vs trial 0.4 (\u22127.2 to 8.0): "
                "agrees only through the wide interval; 3 of 4 sensitivity analyses "
                "lose it. A wrong pass.",
            ),
        ],
    ),
]


def fig_case_studies():
    """Showcase of three runs, as EmulatRx's Figure 5, but each card is condensed by hand
    from the run's own report and Supervisor log (eval/results/flows_export.json), not
    summarised by an LLM. The strip at the foot shows the risk difference against the
    trial's (eval/results/breadth_mimic-v1_vs_v2.md)."""
    import textwrap

    from matplotlib.patches import FancyBboxPatch

    colour = dict(AGENT_COLOUR, Supervisor="#8a8a8a", Concordance=GREEN)
    rd = [((-2.19, -11.8, 7.45), (-0.8, -4.5, 2.9)), None, ((23.6, -3.01, 50.1), (0.4, -7.2, 8.0))]
    wrap, pad, gap, strip = 43, 0.45, 0.9, 6.5
    heights = [
        sum(len(textwrap.wrap(t, wrap)) + 1 + 2 * pad for _, t in st) + gap * (len(st) - 1)
        for _, _, _, st in CASES
    ]
    top = max(heights) + 4.0
    total = top + strip
    fig, ax = plt.subplots(figsize=(7.4, total * 0.118))
    ax.set_xlim(0, 3)
    ax.set_ylim(0, total)
    ax.axis("off")
    cw = 0.95
    for i, (title, verdict, vc, steps) in enumerate(CASES):
        x0 = i + 0.025
        ax.add_patch(
            FancyBboxPatch(
                (x0, 0.0),
                cw,
                total - 0.1,
                boxstyle="round,pad=0,rounding_size=0.03",
                fc="white",
                ec=INK,
                lw=0.9,
                mutation_aspect=total / 3,
            )
        )
        ax.text(
            x0 + cw / 2,
            total - 0.9,
            title,
            ha="center",
            va="top",
            fontsize=7.4,
            fontweight="bold",
            color=INK,
        )
        ax.text(
            x0 + cw / 2,
            total - 2.4,
            verdict,
            ha="center",
            va="top",
            fontsize=6.2,
            color=vc,
            fontweight="bold",
        )
        y = total - 4.0
        for k, (agent, text) in enumerate(steps):
            lines = textwrap.wrap(text, wrap)
            h = len(lines) + 1 + 2 * pad
            c = colour[agent]
            ax.add_patch(
                FancyBboxPatch(
                    (x0 + 0.035, y - h),
                    cw - 0.07,
                    h,
                    boxstyle="square,pad=0",
                    fc=c,
                    ec="none",
                    alpha=0.16,
                )
            )
            ax.add_patch(
                FancyBboxPatch(
                    (x0 + 0.035, y - h), 0.016, h, boxstyle="square,pad=0", fc=c, ec="none"
                )
            )
            ax.text(
                x0 + 0.07,
                y - pad,
                agent,
                ha="left",
                va="top",
                fontsize=6.3,
                fontweight="bold",
                color=INK,
            )
            ax.text(
                x0 + 0.07,
                y - pad - 1.05,
                "\n".join(lines),
                ha="left",
                va="top",
                fontsize=5.6,
                color=INK,
                linespacing=1.15,
            )
            y -= h
            if k < len(steps) - 1:
                ax.annotate(
                    "",
                    xy=(x0 + cw / 2, y - gap + 0.05),
                    xytext=(x0 + cw / 2, y - 0.05),
                    arrowprops={"arrowstyle": "-|>", "color": INK2, "lw": 0.7, "mutation_scale": 6},
                )
                y -= gap
        # result strip: risk difference (points), emulation vs trial
        lo, hi = -15.0, 55.0
        sx0, sx1 = x0 + 0.2, x0 + cw - 0.06

        def sx(v, sx0=sx0, sx1=sx1, lo=lo, hi=hi):
            return sx0 + (v - lo) / (hi - lo) * (sx1 - sx0)

        base = 1.4
        ax.plot([sx0, sx1], [base, base], color=INK2, lw=0.6)
        for v in (0, 25, 50):
            ax.plot([sx(v)] * 2, [base, base - 0.4], color=INK2, lw=0.6)
            ax.text(sx(v), base - 0.6, f"{v:g}", ha="center", va="top", fontsize=5.2, color=INK2)
        ax.plot([sx(0)] * 2, [base, base + 4.6], color=GRID, lw=0.8, zorder=0)
        ax.text(
            x0 + cw / 2,
            strip - 0.2,
            "Risk difference, points",
            ha="center",
            va="top",
            fontsize=5.8,
            color=INK2,
        )
        if rd[i] is None:
            ax.text(
                x0 + cw / 2,
                base + 2.2,
                "No estimate: the run stopped at the audit",
                ha="center",
                va="center",
                fontsize=6.0,
                color=INK2,
                style="italic",
            )
            continue
        for (est, a, b), yy, lab, col in (
            (rd[i][0], base + 3.3, "Emulation", vc),
            (rd[i][1], base + 1.4, "Trial", INK),
        ):
            ax.plot([sx(a), sx(b)], [yy, yy], color=col, lw=1.6, solid_capstyle="round")
            ax.scatter([sx(est)], [yy], s=16, color=col, ec="white", lw=0.6, zorder=3)
            ax.text(sx0 - 0.015, yy, lab, ha="right", va="center", fontsize=5.4, color=INK)
    used = [
        "Trialist",
        "Repair (rules)",
        "Clinician",
        "Informatician",
        "Protocol Auditor",
        "Data Support Gate",
        "Statistician",
        "Supervisor",
        "Concordance",
    ]
    handles = [Patch(fc=colour[a], label=a) for a in used]
    ax.legend(
        handles=handles,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.0),
        ncol=5,
        fontsize=6.2,
        handlelength=1.0,
        columnspacing=1.0,
    )
    save(fig, "fig_case_studies")


def fig_trial_report():
    """One-page graphical report of an emulated trial (RSI under CA, pipeline v2). Every number
    is read from the run's report.md (eval/results/flows_export.json); counts under 11 stay
    suppressed. The balance panel is the pre-analysis check on complete cases."""
    import re

    from matplotlib.gridspec import GridSpec

    d = json.loads((RES / "flows_export.json").read_text("utf-8"))
    md = d["runs"]["mimic-breadth-v2"]["NCT05277896"]["report_md"]

    def section(head):
        i = md.index(head)
        j = md.find("\n## ", i + 3)
        return md[i : j if j > 0 else None]

    gate = re.findall(
        r"^\| ([A-Za-z -]+) \| \S+ (green|amber|red) \|", section("## Data Support Gate"), re.M
    )
    att = re.findall(r"^\| ([^|]+?) \| (\d+) \| ([^|]+) \|", section("## Attrition"), re.M)
    bal = re.findall(
        r"^\| ([a-z_]+) \| (\d+)% \| ([\d.]+) \| ([\d.]+) \|", section("## Covariate balance"), re.M
    )
    status = re.findall(
        r"^\| (?:I|E|NU)\d+ \([a-z]+\)[^|]*\| (compiled|not_compiled|not_emulable) \|",
        section("## Compiled cohort"),
        re.M,
    )

    fig = plt.figure(figsize=(7.4, 9.4))
    gs = GridSpec(4, 2, figure=fig, height_ratios=[0.32, 2.3, 2.2, 1.7], hspace=0.62, wspace=0.32)
    # header
    ax = fig.add_subplot(gs[0, :])
    ax.axis("off")
    ax.add_patch(plt.Rectangle((0, 0), 1, 1, transform=ax.transAxes, fc="#eef4fc", ec="none"))
    ax.text(
        0.015,
        0.68,
        "Target trial emulation: RSI (NCT05277896), ketamine vs etomidate for emergency intubation",
        fontsize=8.6,
        fontweight="bold",
        color=INK,
        transform=ax.transAxes,
        va="center",
    )
    ax.text(
        0.015,
        0.27,
        "MIMIC-IV 3.1, OMOP CDM 5.4  \u00b7  pipeline v2 (CA)  \u00b7  "
        "AUTO-APPROVED BENCHMARK RUN: no person reviewed; not for clinical use",
        fontsize=6.4,
        color=INK2,
        transform=ax.transAxes,
        va="center",
    )

    # (a) specification
    ax = fig.add_subplot(gs[1, 0])
    ax.axis("off")
    panel_tag(ax, "a")
    ax.set_title("Target trial specification", fontsize=7.6, loc="left", color=INK)
    rows = [
        (
            "Eligibility",
            f"{len(status)} criteria: {status.count('compiled')} compiled, "
            f"{status.count('not_compiled')} not compiled, "
            f"{status.count('not_emulable')} not emulable; new users only",
        ),
        ("Strategies", "ketamine vs etomidate (active comparator), started within 24 h"),
        ("Time zero", "ICU admission (rule tz-v1); follow-up from the first drug"),
        ("Outcome", "all-cause in-hospital death, 28 days"),
        ("Design", "new users, active comparator; each patient follows the drug started first"),
        (
            "Confounders",
            "20 proposed by the Clinician; 14 adjusted for, including 4 "
            "standard severity covariates",
        ),
        ("Analysis", "IPTW with multiple imputation (20 sets), Crump trimming, bootstrap CIs"),
    ]
    import textwrap

    y = 0.96
    for k, v in rows:
        lines = textwrap.wrap(v, 44)
        ax.text(
            0.0, y, k, fontsize=6.3, fontweight="bold", color=INK, va="top", transform=ax.transAxes
        )
        ax.text(
            0.27,
            y,
            "\n".join(lines),
            fontsize=6.1,
            color=INK,
            va="top",
            transform=ax.transAxes,
            linespacing=1.15,
        )
        y -= 0.062 * len(lines) + 0.045
        ax.plot([0, 1], [y + 0.02, y + 0.02], color=GRID, lw=0.6, transform=ax.transAxes)

    # (b) gate
    ax = fig.add_subplot(gs[1, 1])
    ax.axis("off")
    panel_tag(ax, "b")
    ax.set_title("Data Support Gate: amber", fontsize=7.6, loc="left", color=INK)
    col = {"green": GREEN, "amber": YELLOW, "red": "#d03b3b"}
    for i, (name, st) in enumerate(gate):
        yy = 0.94 - i * (0.9 / max(len(gate) - 1, 1))
        ax.scatter([0.04], [yy], s=42, color=col[st], transform=ax.transAxes, ec="white")
        ax.text(0.1, yy, name, fontsize=6.4, va="center", color=INK, transform=ax.transAxes)
        ax.text(
            0.98, yy, st, fontsize=6.0, va="center", ha="right", color=INK2, transform=ax.transAxes
        )

    # (c) attrition
    ax = fig.add_subplot(gs[2, 0])
    panel_tag(ax, "c")
    ax.set_title("Attrition (counts under 11 suppressed)", fontsize=7.6, loc="left", color=INK)
    labels = [re.sub(r" \(exclusion, does not meet\)", "", a[0]).split(":")[0] for a in att]
    labels = [
        lab.replace("Persons in the database", "In the database")
        .replace("With the index (time-zero) event", "ICU admission (time zero)")
        .replace("Index inside an observation period, alive at time zero", "Observed, alive")
        for lab in labels
    ]
    vals = [int(a[1]) for a in att] + [319 + 150, 362]
    labels += ["Started either drug", "Analysed (after trimming)"]
    yy = range(len(vals))[::-1]
    ax.barh(list(yy), vals, color=[BLUE] * (len(vals) - 2) + [AQUA, GREEN], height=0.62)
    ax.set_xscale("log")
    ax.set_yticks(list(yy))
    ax.set_yticklabels(labels, fontsize=5.9)
    for y_, v in zip(yy, vals, strict=True):
        ax.text(v * 1.12, y_, f"{v:,}", va="center", fontsize=5.6, color=INK)
    ax.set_xlim(100, 2e6)
    ax.tick_params(axis="x", labelsize=5.8)
    ax.set_xlabel("Patients (log scale)", fontsize=6.2)

    # (d) balance
    ax = fig.add_subplot(gs[2, 1])
    panel_tag(ax, "d")
    ax.set_title("Balance check before the analysis", fontsize=7.6, loc="left", color=INK)
    names = [
        b[0].replace("_", " ").replace("acute respiratory distress syndrome ards", "ARDS")
        for b in bal
    ]
    yy = list(range(len(bal)))[::-1]
    for y_, b in zip(yy, bal, strict=True):
        ax.plot([float(b[2]), float(b[3])], [y_, y_], color=GRID, lw=1.2, zorder=1)
    ax.scatter([float(b[2]) for b in bal], yy, s=14, color=INK2, label="unweighted", zorder=2)
    ax.scatter([float(b[3]) for b in bal], yy, s=14, color=ORANGE, label="weighted", zorder=3)
    ax.axvline(0.1, color=INK2, lw=0.6, ls=(0, (3, 2)))
    ax.set_yticks(yy)
    ax.set_yticklabels(names, fontsize=5.7)
    ax.tick_params(axis="x", labelsize=5.8)
    ax.set_xlabel("Standardised mean difference", fontsize=6.2)
    ax.legend(fontsize=5.6, loc="lower right")
    ax.text(
        0.0,
        -0.22,
        "Complete cases only (40 of 469), before imputation. In the primary "
        "analysis\n(imputed) the largest weighted SMD was 0.08.",
        fontsize=5.6,
        color=INK2,
        transform=ax.transAxes,
        va="top",
    )

    # (e) estimates
    ax = fig.add_subplot(gs[3, 0])
    panel_tag(ax, "e")
    ax.set_title("Ratio estimates (28 days)", fontsize=7.6, loc="left", color=INK)
    est = [
        ("HR (primary)", 0.946, 0.570, 1.571),
        ("RR", 0.917, 0.622, 1.353),
        ("OR", 0.891, 0.531, 1.493),
    ]
    for i, (_k, e, lo, hi) in enumerate(est):
        y_ = len(est) - 1 - i
        ax.plot([lo, hi], [y_, y_], color=GREEN, lw=1.6, solid_capstyle="round")
        ax.scatter([e], [y_], s=18, color=GREEN, ec="white", zorder=3)
        ax.text(1.75, y_, f"{e:.2f} ({lo:.2f} to {hi:.2f})", fontsize=5.8, va="center", color=INK)
    ax.axvline(1, color=INK2, lw=0.6)
    ax.set_xscale("log")
    ax.set_xlim(0.4, 3.4)
    ax.set_xticks([0.5, 1, 1.5])
    ax.set_xticklabels(["0.5", "1", "1.5"], fontsize=5.8)
    ax.xaxis.set_minor_formatter(NullFormatter())
    ax.set_yticks(range(len(est)))
    ax.set_yticklabels([e[0] for e in est][::-1], fontsize=6.0)
    ax.set_xlabel("Ketamine vs etomidate", fontsize=6.2)
    ax.set_ylim(-0.6, len(est) - 0.4)

    # (f) agreement
    ax = fig.add_subplot(gs[3, 1])
    panel_tag(ax, "f")
    ax.set_title("Against the trial: risk difference", fontsize=7.6, loc="left", color=INK)
    for y_, (_k, e, lo, hi, c) in enumerate(
        [("Trial", -0.8, -4.5, 2.9, INK), ("Emulation", -2.19, -11.8, 7.45, GREEN)]
    ):
        ax.plot([lo, hi], [y_, y_], color=c, lw=1.6, solid_capstyle="round")
        ax.scatter([e], [y_], s=18, color=c, ec="white", zorder=3)
    ax.axvline(0, color=INK2, lw=0.6)
    ax.set_yticks([0, 1])
    ax.set_yticklabels(["Trial", "Emulation"], fontsize=6.0)
    ax.set_ylim(-0.6, 1.6)
    ax.set_xlim(-15, 12)
    ax.tick_params(axis="x", labelsize=5.8)
    ax.set_xlabel("Points (risk 24.3% vs 26.5%)", fontsize=6.2)
    ax.text(
        0.0,
        -0.3,
        "Agrees on all four pre-registered measures, and again under\n"
        "multiple imputation (sensitivity analysis).",
        fontsize=5.6,
        color=INK2,
        transform=ax.transAxes,
        va="top",
    )
    save(fig, "fig_trial_report")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    fig_forest()
    fig_stages()
    fig_decisions()
    fig_supicu()
    fig_validity()
    fig_reference()
    fig_concepts_radar()
    fig_elements()
    fig_concept_map()
    fig_capabilities()
    fig_knowledge_graph()
    fig_agent_flow()
    fig_case_studies()
    fig_trial_report()
