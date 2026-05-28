"""Per-attempt sub-test pass rate.

Surfaces the granular signal the binary pass@k metric hides: how many of each
task's pytest assertions Flash got right on each attempt. Reward = 1 only when
*all* assertions pass; everything else is reward = 0 regardless of how close.

Each task in samples/ runs N pytest assertions (its verifier's `tests/test.sh`
loop). For every attempt we plot:
  - bar height = passed / total (%)
  - "X/Y" raw count above each bar
  - bars that hit 100% (i.e., reward = 1) get the pass-green fill; others blue

Data sources (canonical):
  T1  logs/01-saas-revenue-recognition-monthly-close/flash/<trial>/verifier/ctrf.json
  T2  logs/02-parcel-landed-cost-margin-audit/flash/<trial>/verifier/ctrf.json
  T3  logs/03-logistics-carrier-settlement-audit/flash/<trial>/verifier/ctrf.json
  T4  logs/05-equity-vesting-true-up-close/flash/<trial>/verifier/ctrf.json
  T5  logs/06-pharmacy-340b-rebate-workbook/flash/<trial>/verifier/ctrf.json

Re-render:  python per_attempt_tests.py
"""

import matplotlib.pyplot as plt
import matplotlib as mpl

# ---------------------------------------------------------------------------
# Shared style — keep in sync across every figures/*.py script
# ---------------------------------------------------------------------------
COLOR_PRIMARY = "#2E5E8C"
COLOR_ACCENT = "#D9534F"
COLOR_PASS = "#5CB85C"
COLOR_NEUTRAL = "#8A8A8A"
COLOR_BG_LIGHT = "#F2F4F7"
COLOR_TEXT = "#1A1A1A"
COLOR_THRESHOLD = "#C09030"

mpl.rcParams["font.family"] = ["Helvetica", "Arial", "DejaVu Sans"]
mpl.rcParams["font.size"] = 11
mpl.rcParams["axes.labelsize"] = 11
mpl.rcParams["xtick.labelsize"] = 10
mpl.rcParams["ytick.labelsize"] = 10
mpl.rcParams["legend.fontsize"] = 10
mpl.rcParams["figure.dpi"] = 100


def clean_axes(ax, value_axis="y"):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(COLOR_NEUTRAL)
    ax.spines["bottom"].set_color(COLOR_NEUTRAL)
    ax.spines["left"].set_linewidth(0.8)
    ax.spines["bottom"].set_linewidth(0.8)
    ax.tick_params(colors=COLOR_TEXT, length=0)
    ax.grid(axis=value_axis, linestyle=":", linewidth=0.8, alpha=0.55,
            color=COLOR_NEUTRAL)
    ax.set_axisbelow(True)


# ---------------------------------------------------------------------------
# DATA — canonical per-attempt sub-test counts (extracted from ctrf.json)
# ---------------------------------------------------------------------------
TASKS = [
    "T1 SaaS rev-rec",
    "T2 Parcel landed cost",
    "T3 Carrier settlement",
    "T4 Equity vesting",
    "T5 Pharmacy 340B",
]
PER_ATTEMPT_PASSED = [
    [7,   7,  7],   # T1 byte-identical
    [14, 14, 28],   # T2 — attempt 3 PASSES with 28/28 (green)
    [16, 16, 16],   # T3 byte-identical
    [1,   2,  2],   # T4 — slight variation
    [5,   5,  5],   # T5 byte-identical
]
PER_ATTEMPT_TOTAL = [
    [10, 10, 10],
    [28, 28, 28],
    [17, 17, 17],
    [6,  6,  6],
    [6,  6,  6],
]


# ---------------------------------------------------------------------------
# Render
# ---------------------------------------------------------------------------
def render():
    fig, ax = plt.subplots(figsize=(13.5, 5.8))

    n_tasks = len(TASKS)
    n_attempts = 3
    bar_w = 0.24
    group_centers = list(range(n_tasks))

    # Three offsets per group
    offsets = [-bar_w - 0.04, 0, bar_w + 0.04]

    for ai in range(n_attempts):
        xs = [c + offsets[ai] for c in group_centers]
        heights = [PER_ATTEMPT_PASSED[ti][ai] / PER_ATTEMPT_TOTAL[ti][ai]
                   for ti in range(n_tasks)]
        # Color: green if 100%, blue otherwise
        colors = [COLOR_PASS if h >= 0.9999 else COLOR_PRIMARY for h in heights]
        # Alpha decay by attempt index for some visual rhythm
        alphas = [1.0, 0.78, 0.58][ai]
        bars = ax.bar(xs, heights, width=bar_w, color=colors,
                      alpha=alphas, edgecolor="white", linewidth=0.8,
                      label=f"attempt {ai + 1}" if ai == 0 else None)

        # Raw "X/Y" labels above each bar
        for ti, (bar, h) in enumerate(zip(bars, heights)):
            passed = PER_ATTEMPT_PASSED[ti][ai]
            total = PER_ATTEMPT_TOTAL[ti][ai]
            ax.text(bar.get_x() + bar.get_width() / 2,
                    bar.get_height() + 0.020,
                    f"{passed}/{total}",
                    ha="center", va="bottom",
                    color=COLOR_TEXT, fontsize=9)

    # 100 % reward boundary
    ax.axhline(1.0, color=COLOR_PASS, linestyle="--", linewidth=1.0,
               alpha=0.7)
    ax.text(n_tasks - 0.5, 1.018,
            "100% test pass = reward 1   (anything below = reward 0)",
            ha="right", va="bottom", color=COLOR_PASS,
            fontsize=9, style="italic")

    # X axis
    ax.set_xticks(group_centers)
    ax.set_xticklabels(TASKS, rotation=14, ha="right", color=COLOR_TEXT)
    ax.set_xlim(-0.7, n_tasks - 0.3)

    # Y axis
    ax.set_ylim(0, 1.13)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_yticklabels(["0%", "25%", "50%", "75%", "100%"])
    ax.set_ylabel("% of verifier tests passed", color=COLOR_TEXT)

    clean_axes(ax)

    # Custom legend (attempt 1/2/3 alpha + pass color)
    from matplotlib.patches import Patch
    legend_items = [
        Patch(facecolor=COLOR_PRIMARY, alpha=1.00, edgecolor="white",
              label="attempt 1"),
        Patch(facecolor=COLOR_PRIMARY, alpha=0.78, edgecolor="white",
              label="attempt 2"),
        Patch(facecolor=COLOR_PRIMARY, alpha=0.58, edgecolor="white",
              label="attempt 3"),
        Patch(facecolor=COLOR_PASS, alpha=1.00, edgecolor="white",
              label="reward = 1 (all tests passed)"),
    ]
    ax.legend(handles=legend_items, loc="upper left",
              frameon=False, ncol=4, bbox_to_anchor=(0, -0.18))

    # Title + subtitle
    fig.suptitle("Per-attempt sub-test pass rate",
                 x=0.06, y=0.97, ha="left",
                 fontsize=14, fontweight="bold", color=COLOR_TEXT)
    fig.text(0.06, 0.925,
             "Each verifier runs N pytest assertions; bars show how many passed in each of 3 trials. "
             "Reward is all-or-nothing — only 100% bars produce reward = 1.",
             ha="left", color=COLOR_NEUTRAL, fontsize=10, style="italic")

    fig.tight_layout(rect=[0, 0.04, 1, 0.88])
    fig.savefig("per_attempt_tests.png", dpi=300, bbox_inches="tight",
                pad_inches=0.4, facecolor="white")
    print("wrote per_attempt_tests.png")


if __name__ == "__main__":
    render()
