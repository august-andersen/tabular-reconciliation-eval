"""Task × failure-mode coverage heatmap.

Rows: the 5 final tasks.
Cols: local FM labels (FM-1, FM-2, FM-3) — see the README's "What kinds of
      failures dominate" section for definitions.
Cells: primary (dark) / stack (medium) / – (light).

Re-render:  python task_fm_heatmap.py
"""

import matplotlib.pyplot as plt
import matplotlib as mpl
from matplotlib.patches import Rectangle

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


# ---------------------------------------------------------------------------
# DATA — task × FM coverage matrix
# ---------------------------------------------------------------------------
TASKS = [
    "T1  SaaS rev-rec",
    "T2  Parcel landed cost",
    "T3  Carrier settlement",
    "T4  Equity vesting",
    "T5  Pharmacy 340B",
]
FM_COLS = [
    ("FM-1", "schemas"),
    ("FM-2", "cascade"),
    ("FM-3", "arithmetic"),
]

# rows × cols matrix of cell states: "primary", "stack", "—"
CELLS = [
    ["primary", "stack",   "—"     ],   # T1 SaaS — FM-1 primary, FM-2 cascade stack
    ["primary", "stack",   "—"     ],   # T2 Parcel — FM-1 primary, FM-2 distractor stack
    ["primary", "stack",   "stack" ],   # T3 Carrier — FM-1 primary, FM-2 + FM-3 stacks
    ["primary", "—",       "stack" ],   # T4 Equity — FM-1 primary, FM-3 stack
    ["primary", "stack",   "—"     ],   # T5 Pharmacy — FM-1 primary, FM-2 stack
]

CELL_STYLE = {
    "primary": dict(facecolor=COLOR_PRIMARY, alpha=0.92, text_color="white",
                    text="●●●", weight="bold"),
    "stack":   dict(facecolor=COLOR_PRIMARY, alpha=0.34, text_color=COLOR_TEXT,
                    text="●●", weight="normal"),
    "—":       dict(facecolor=COLOR_BG_LIGHT, alpha=1.00, text_color=COLOR_NEUTRAL,
                    text="—", weight="normal"),
}


# ---------------------------------------------------------------------------
# Render
# ---------------------------------------------------------------------------
def render():
    n_rows = len(TASKS)
    n_cols = len(FM_COLS)

    fig, ax = plt.subplots(figsize=(11, 6.4))

    cell = 1.0
    grid_w = n_cols * cell
    grid_h = n_rows * cell

    ax.set_xlim(-3.6, grid_w + 0.3)
    ax.set_ylim(grid_h + 2.0, -1.4)
    ax.set_aspect("equal")
    ax.axis("off")

    # Cells
    for r in range(n_rows):
        for c in range(n_cols):
            state = CELLS[r][c]
            style = CELL_STYLE[state]
            ax.add_patch(Rectangle(
                (c * cell + 0.05, r * cell + 0.05),
                cell - 0.10, cell - 0.10,
                facecolor=style["facecolor"], edgecolor="white",
                linewidth=2.5, alpha=style["alpha"],
            ))
            ax.text(c * cell + 0.5, r * cell + 0.5, style["text"],
                    ha="center", va="center",
                    color=style["text_color"],
                    fontsize=13, fontweight=style["weight"])

    # Row labels (tasks)
    for r, t in enumerate(TASKS):
        ax.text(-0.18, r * cell + 0.5, t,
                ha="right", va="center", color=COLOR_TEXT, fontsize=10.5)

    # Column labels — FM short bold only; descriptors go into the subtitle
    for c, (short, _full) in enumerate(FM_COLS):
        ax.text(c * cell + 0.5, -0.18, short,
                ha="center", va="bottom", color=COLOR_TEXT,
                fontsize=13, fontweight="bold")

    # Legend strip below the grid — shorter labels, generous spacing
    legend_y = n_rows * cell + 0.65
    legend_x = -0.4
    items = [
        ("primary", "●●●", "primary FM"),
        ("stack",   "●●",  "stack FM"),
        ("—",       "—",   "not exercised"),
    ]
    item_spacing = 2.2
    for state, glyph, label in items:
        style = CELL_STYLE[state]
        ax.add_patch(Rectangle(
            (legend_x, legend_y), 0.42, 0.42,
            facecolor=style["facecolor"], edgecolor="white",
            linewidth=2, alpha=style["alpha"],
        ))
        ax.text(legend_x + 0.21, legend_y + 0.21, glyph,
                ha="center", va="center",
                color=style["text_color"], fontsize=10,
                fontweight=style["weight"])
        ax.text(legend_x + 0.58, legend_y + 0.21, label,
                ha="left", va="center", color=COLOR_TEXT, fontsize=9.5)
        legend_x += item_spacing

    # Title + 2-line subtitle (line 2 carries the FM glossary)
    fig.suptitle("Task × failure-mode coverage",
                 x=0.05, y=0.97, ha="left",
                 fontsize=14, fontweight="bold", color=COLOR_TEXT)
    fig.text(0.05, 0.928,
             "All 5 tasks anchor on FM-1; stack shows secondary FMs each task also exercises.",
             ha="left", color=COLOR_NEUTRAL, fontsize=10, style="italic")
    fig.text(0.05, 0.892,
             "FM-1 = strict schemas  ·  FM-2 = multi-step cascade  ·  FM-3 = compounding arithmetic   "
             "(local labels; see Methodology for §B2 mapping)",
             ha="left", color=COLOR_NEUTRAL, fontsize=9.5)

    fig.tight_layout(rect=[0, 0, 1, 0.86])
    fig.savefig("task_fm_heatmap.png", dpi=300, bbox_inches="tight",
                pad_inches=0.45, facecolor="white")
    print("wrote task_fm_heatmap.png")


if __name__ == "__main__":
    render()
