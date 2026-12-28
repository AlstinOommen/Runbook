"""Rebuild the README figure from the saved measurements with Matplotlib 3.8."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

here = Path(__file__).resolve().parent


def load(filename):
    return json.loads((here.parent / filename).read_text(encoding="utf-8-sig"))


ink = "#192d38"
muted = "#526775"
plt.rcParams.update(
    {
        "font.size": 12,
        "text.color": ink,
        "axes.labelcolor": muted,
        "xtick.color": muted,
        "ytick.color": muted,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": False,
        "axes.spines.bottom": False,
        "xtick.major.size": 0,
        "ytick.major.size": 0,
        "axes.axisbelow": True,
        "grid.color": "#dae2e5",
    }
)
fig, ax = plt.subplots(figsize=(10, 4.65))
data = load("llm_results.json")
ax.set_axis_off()
for col, (group, count) in enumerate(
    [("ordinary", 12), ("conflict", 3), ("ambiguous", 3)]
):
    ax.text(col + 0.44, 4.75, group.capitalize(), ha="center", weight="bold")
    for row, (key, label) in enumerate(
        [
            ("fixed", "Fixed"),
            ("keywords", "Keywords"),
            ("learned", "Telemetry"),
            ("qwen", "Qwen"),
            ("hybrid", "Hybrid"),
        ]
    ):
        y = 4 - row
        if col == 0:
            ax.text(-0.07, y, label, ha="right", va="center")
        n = data["correct"][group][key]
        ax.barh(y, 0.65, left=col, height=0.42, color="#e1e9eb")
        ax.barh(
            y,
            0.65 * n / count,
            left=col,
            height=0.42,
            color="#087766" if group != "conflict" else "#ae4d14",
        )
        ax.text(col + 0.68, y, f"{n}/{count}", va="center", fontsize=11)
ax.set(xlim=(-0.53, 2.96), ylim=(-0.55, 5.15))

fig.text(0.025, 0.913, "Correct first probe by report type", fontsize=19, weight="bold")
fig.text(
    0.025,
    0.84,
    "18 simulated incidents  /  one permitted probe per decision",
    color=muted,
    fontsize=11,
)
fig.tight_layout(rect=(0.01, 0.01, 0.99, 0.81))
fig.savefig(here / "results.png", dpi=160, facecolor="white")
