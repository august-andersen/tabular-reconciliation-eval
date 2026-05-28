"""Industry x mechanism coverage matrix.

Shows the diversity dimension of the 5 final tasks: 5 distinct industries
crossed with 5 distinct firing mechanisms. Each task occupies a single cell.

Re-render:  python industry_matrix.py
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
# DATA — (task, industry, mechanism) triples
# ---------------------------------------------------------------------------
INDUSTRIES = [
    "SaaS finance",
    "Intl parcel logistics",
    "3PL freight ops",
    "Equity comp accounting",
    "Hospital pharmacy compliance",
]
MECHANISMS = [
    "Boundary trap",
    "Distractor cascade",
    "Scope-placement pivot",
    "Unit conflation",
    "Schema-narrow",
]
PLACEMENTS = [
    (0, 0, "T1"),   # SaaS finance × Boundary trap
    (1, 1, "T2"),   # Parcel × Distractor cascade
    (2, 2, "T3"),   # 3PL freight × Scope-placement pivot
    (3, 3, "T4"),   # Equity comp × Unit conflation
    (4, 4, "T5"),   # Pharmacy × Schema-narrow
]


# ---------------------------------------------------------------------------
# Render
# ---------------------------------------------------------------------------
def render():
    n_rows = len(INDUSTRIES)
    n_cols = len(MECHANISMS)

    # Wider figure so column labels get room; row labels go left
    fig, ax = plt.subplots(figsize=(12, 6.4))

    cell = 1.0
    grid_origin_x = 0.0
    grid_origin_y = 0.0
    grid_width = n_cols * cell
    grid_height = n_rows * cell

    ax.set_xlim(-3.0, grid_width + 0.3)        # leave room left for row labels
    ax.set_ylim(grid_height + 1.4, -0.2)       # leave room top for col labels; y inverted
    ax.set_aspect("equal")
    ax.axis("off")

    # Background grid (light cells)
    for r in range(n_rows):
        for c in range(n_cols):
            ax.add_patch(Rectangle(
                (c * cell + 0.04, r * cell + 0.04),
                cell - 0.08, cell - 0.08,
                facecolor=COLOR_BG_LIGHT, edgecolor="white", linewidth=2,
            ))

    # Filled placement cells
    for (r, c, tag) in PLACEMENTS:
        ax.add_patch(Rectangle(
            (c * cell + 0.04, r * cell + 0.04),
            cell - 0.08, cell - 0.08,
            facecolor=COLOR_PRIMARY, edgecolor="white", linewidth=2,
            alpha=0.92,
        ))
        ax.text(c * cell + 0.5, r * cell + 0.5, tag,
                ha="center", va="center", color="white",
                fontsize=15, fontweight="bold")

    # Row labels (industries) — right-aligned to the left of the grid
    for r, ind in enumerate(INDUSTRIES):
        ax.text(-0.18, r * cell + 0.5, ind,
                ha="right", va="center", color=COLOR_TEXT, fontsize=10.5)

    # Column labels (mechanisms) — above grid, rotated for breathing room
    for c, mech in enumerate(MECHANISMS):
        ax.text(c * cell + 0.5, -0.30, mech,
                ha="center", va="bottom", color=COLOR_TEXT, fontsize=9.5,
                fontweight="bold", rotation=22)

    # Title + subtitle (figure-level, top-left)
    fig.suptitle("Industry × mechanism coverage",
                 x=0.05, y=0.97, ha="left",
                 fontsize=14, fontweight="bold", color=COLOR_TEXT)
    fig.text(0.05, 0.925,
             "5 tasks · 5 industries · 5 firing mechanisms · each task occupies a unique cell — no mechanism is repeated",
             ha="left", color=COLOR_NEUTRAL, fontsize=10, style="italic")

    fig.tight_layout(rect=[0, 0, 1, 0.88])
    fig.savefig("industry_matrix.png", dpi=300, bbox_inches="tight",
                pad_inches=0.45, facecolor="white")
    print("wrote industry_matrix.png")


if __name__ == "__main__":
    render()
