"""Per-task scoreboard — pass@1, pass@3, and best sub-test pass.

Q2 headline numbers as an editorial table. Clean newspaper-style layout: big
bold title, grey italic subtitle, thin row dividers, bold header underline,
bold aggregate over-line. Uniform text color throughout — no per-row tinting
or per-cell highlighting.

Re-render:  python scoreboard.py
"""

import matplotlib.pyplot as plt
import matplotlib as mpl
from matplotlib.patches import Rectangle

# ---------------------------------------------------------------------------
# Shared style
# ---------------------------------------------------------------------------
COLOR_TEXT = "#1A1A1A"
COLOR_NEUTRAL = "#8A8A8A"
COLOR_DIVIDER_LIGHT = "#E2E6EB"
COLOR_DIVIDER_HEAVY = "#1A1A1A"

mpl.rcParams["font.family"] = ["Helvetica", "Arial", "DejaVu Sans"]
mpl.rcParams["figure.dpi"] = 100


# ---------------------------------------------------------------------------
# DATA
# ---------------------------------------------------------------------------
ROWS = [
    # (task_label,                     pass@1,  pass@3,  best,  total)
    ("T1   SaaS revenue recognition",  0.000, 0,  7, 10),
    ("T2   Parcel landed cost",        0.333, 1, 28, 28),
    ("T3   Carrier settlement",        0.000, 0, 16, 17),
    ("T4   Equity vesting",            0.000, 0,  2,  6),
    ("T5   Pharmacy 340B",             0.000, 0,  5,  6),
]
AGG_PASS_1 = sum(r[1] for r in ROWS) / len(ROWS)
AGG_PASS_3 = sum(r[2] for r in ROWS) / len(ROWS)
AGG_BEST = sum(r[3] for r in ROWS)
AGG_TOTAL = sum(r[4] for r in ROWS)


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------
COL_WIDTHS = {
    "task":   6.6,
    "pass1":  2.4,
    "pass3":  2.4,
    "best":   3.0,
}
ROW_H = 1.05
HEADER_H = 1.10
TITLE_BLOCK_H = 2.4         # space for title + subtitle + breathing room
BOTTOM_PAD = 1.10           # room for footnote
SIDE_PAD = 0.7
INNER_PAD = 0.25            # cell text inset from column right edge


# ---------------------------------------------------------------------------
# Render
# ---------------------------------------------------------------------------
def render():
    total_w = sum(COL_WIDTHS.values())
    n_data_rows = len(ROWS) + 1   # +1 aggregate

    fig_w = total_w + SIDE_PAD * 2
    fig_h = (TITLE_BLOCK_H + HEADER_H + n_data_rows * ROW_H + BOTTOM_PAD)

    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    ax.set_xlim(0, fig_w)
    ax.set_ylim(0, fig_h)
    ax.invert_yaxis()
    ax.axis("off")

    # Column x-anchors
    x_task = SIDE_PAD
    x_p1 = x_task + COL_WIDTHS["task"]
    x_p3 = x_p1 + COL_WIDTHS["pass1"]
    x_best = x_p3 + COL_WIDTHS["pass3"]

    def col_right(key):
        return {"pass1": x_p1 + COL_WIDTHS["pass1"],
                "pass3": x_p3 + COL_WIDTHS["pass3"],
                "best":  x_best + COL_WIDTHS["best"]}[key] - INNER_PAD

    # ---------- Title block ----------
    ax.text(SIDE_PAD, 0.55, "Per-task scoreboard",
            ha="left", va="top", color=COLOR_TEXT,
            fontsize=26, fontweight="bold")
    ax.text(SIDE_PAD, 1.55,
            "pass@1 and pass@3 against terminus-2 + gemini/gemini-3.5-flash   ·   "
            "n = 3 trials per task",
            ha="left", va="top", color=COLOR_NEUTRAL,
            fontsize=12, style="italic")

    # ---------- Header row ----------
    header_top = TITLE_BLOCK_H
    header_baseline = header_top + HEADER_H / 2 + 0.06

    headers = [
        (x_task + INNER_PAD,  "Task",                       "left"),
        (col_right("pass1"),  "pass@1",                     "right"),
        (col_right("pass3"),  "pass@3",                     "right"),
        (col_right("best"),   "Best sub-test pass (n = 3)", "right"),
    ]
    for x, label, align in headers:
        ax.text(x, header_baseline, label,
                ha=align, va="center",
                color=COLOR_TEXT, fontsize=11.5, fontweight="bold")

    # Bold underline beneath the header row
    ax.add_patch(Rectangle(
        (SIDE_PAD, header_top + HEADER_H - 0.04),
        total_w, 0.04,
        facecolor=COLOR_DIVIDER_HEAVY, edgecolor="none",
    ))

    # ---------- Data rows ----------
    row_top = header_top + HEADER_H
    for i, (task_label, p1, p3, best, total) in enumerate(ROWS):
        y0 = row_top + i * ROW_H
        y_mid = y0 + ROW_H / 2

        ax.text(x_task + INNER_PAD, y_mid, task_label,
                ha="left", va="center", color=COLOR_TEXT, fontsize=12)

        ax.text(col_right("pass1"), y_mid, f"{p1:.3f}",
                ha="right", va="center", color=COLOR_TEXT, fontsize=12)

        ax.text(col_right("pass3"), y_mid, f"{p3}",
                ha="right", va="center", color=COLOR_TEXT, fontsize=12)

        ax.text(col_right("best"), y_mid, f"{best} / {total}",
                ha="right", va="center", color=COLOR_TEXT, fontsize=12)

        # Light hairline divider between data rows (not before first)
        if i > 0:
            ax.add_patch(Rectangle(
                (SIDE_PAD, y0),
                total_w, 0.012,
                facecolor=COLOR_DIVIDER_LIGHT, edgecolor="none",
            ))

    # ---------- Aggregate row ----------
    agg_y0 = row_top + len(ROWS) * ROW_H
    agg_mid = agg_y0 + ROW_H / 2 + 0.05

    # Bold over-line above the aggregate
    ax.add_patch(Rectangle(
        (SIDE_PAD, agg_y0),
        total_w, 0.04,
        facecolor=COLOR_DIVIDER_HEAVY, edgecolor="none",
    ))

    ax.text(x_task + INNER_PAD, agg_mid, "Aggregate",
            ha="left", va="center", color=COLOR_TEXT,
            fontsize=12.5, fontweight="bold")
    ax.text(col_right("pass1"), agg_mid, f"{AGG_PASS_1:.3f}",
            ha="right", va="center", color=COLOR_TEXT,
            fontsize=12.5, fontweight="bold")
    ax.text(col_right("pass3"), agg_mid, f"{AGG_PASS_3:.3f}",
            ha="right", va="center", color=COLOR_TEXT,
            fontsize=12.5, fontweight="bold")
    ax.text(col_right("best"), agg_mid, f"{AGG_BEST} / {AGG_TOTAL}",
            ha="right", va="center", color=COLOR_TEXT,
            fontsize=12.5, fontweight="bold")

    # ---------- Footnote ----------
    fn_y = agg_y0 + ROW_H + 0.35
    ax.text(SIDE_PAD, fn_y,
            "pass@1 = mean reward across n = 3 trials per task   ·   "
            "pass@3 = 1 if any of 3 trials passed   ·   "
            "Best sub-test pass = max(passed / total tests) across the 3 trials",
            ha="left", va="top", color=COLOR_NEUTRAL,
            fontsize=9.5, style="italic")

    fig.tight_layout(pad=0.6)
    fig.savefig("scoreboard.png", dpi=300, bbox_inches="tight",
                pad_inches=0.5, facecolor="white")
    print("wrote scoreboard.png")


if __name__ == "__main__":
    render()
