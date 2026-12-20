"""Draw both study figures from the eight published baseline rows."""

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.ticker import StrMethodFormatter
import numpy as np
import pandas as pd

from .analysis import median_reductions

STYLES = {"summer": ("#A94415", "o"), "winter": ("#175B88", "s")}
INK = "#192F42"
MUTED = "#455E70"
GRID = "#DBE3E7"


def _axes(ax):
    ax.spines[:].set_visible(False)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, pad=8, labelsize=11, colors=MUTED)


def imports_figure(table: pd.DataFrame):
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.2))
    fig.subplots_adjust(left=0.075, right=0.99, bottom=0.25, top=0.84, wspace=0.20)
    reductions = median_reductions(table)
    panels = [
        ("import_kwh", "Daily grid imports (kWh/day)", [1000, 1500, 2000, 2500], 1),
        ("peak_import_kw", "Peak grid imports (kW)", [100, 125, 150, 175, 200], 2),
    ]
    for i, (metric, title, ticks, decimals) in enumerate(panels):
        ax = axes[i]
        _axes(ax)
        ax.set_title(title, loc="left", pad=16, fontsize=15, weight="bold", color=INK)
        ax.set_yticks(ticks)
        ax.set_ylim(ticks[0] * 0.95, ticks[-1] * 1.03)
        ax.hlines(ticks, 17, 81, color=GRID, lw=0.8, zorder=0)
        ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        ax.set(xlim=(17, 104), xticks=[20, 40, 60, 80])
        ax.xaxis.set_major_formatter(StrMethodFormatter("{x:.0f}%"))
        ax.set_xlabel("Homes with rooftop solar", color=INK, fontsize=11, labelpad=10)
        for season, (colour, marker) in STYLES.items():
            data = table[table.season == season].sort_values("adoption_pct")
            x = data.adoption_pct
            median = data[f"{metric}_p50"]
            ax.fill_between(x, data[f"{metric}_p05"], data[f"{metric}_p95"],
                            color=colour, alpha=0.14, lw=0)
            ax.plot(x, median, color=colour, marker=marker, lw=2.6, markersize=8,
                    markeredgecolor="white", markeredgewidth=1.3)
            change = reductions.loc[season].iloc[i]
            label = f"{season.title()}\n−{change:.{decimals}f}%"
            ax.text(83, median.iloc[-1], label, va="center", color=colour,
                    weight="bold", fontsize=11, linespacing=1.4)

    fig.text(0.5, 0.035, "Lines show medians. Shading spans P5–P95 across 5,000 days per season. "
             "Changes compare 20% with 80% adoption.", ha="center", color=MUTED, fontsize=10.5)
    return fig


def incremental_figure(table: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(10, 4.6))
    fig.subplots_adjust(left=0.31, right=0.86, bottom=0.16, top=0.76)
    fig.text(0.04, 0.89, "How much of the extra solar generation was used locally?",
             fontsize=15, weight="bold", color=INK)
    fig.text(0.04, 0.81, "Markers show medians. Bars span P5–P95 across 5,000 paired days per season.",
             fontsize=11, color=MUTED)
    _axes(ax)
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set(xlim=(-1, 101), ylim=(-0.5, 2.5), yticks=[], xticks=np.arange(0, 101, 20))
    ax.xaxis.set_major_formatter(StrMethodFormatter("{x:.0f}%"))

    steps = table.dropna(subset=["from_pct"]).sort_values("adoption_pct")
    for i, (level, group) in enumerate(steps.groupby("adoption_pct")):
        label = f"{group.from_pct.iloc[0]:.0f}% → {level:.0f}%"
        ax.text(-51, 2 - i, label, va="center", color=INK, fontsize=12, weight="bold")
        for season, (colour, marker) in STYLES.items():
            row = group[group.season == season].iloc[0]
            y = 2 - i + (0.17 if season == "summer" else -0.17)
            ax.text(-20, y, season.title(), va="center", color=colour, fontsize=11)
            ax.hlines(y, row.incremental_pct_p05, row.incremental_pct_p95,
                      color=colour, lw=3, alpha=0.6)
            ax.plot(row.incremental_pct_p50, y, marker, markersize=9,
                    color=colour, markeredgecolor="white")
            ax.text(120, y, f"{row.incremental_pct_p50:.2f}%", color=colour,
                    va="center", ha="right", fontsize=11, weight="bold")
    return fig


def save_figures(table: pd.DataFrame, directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name, draw in [("grid-imports", imports_figure), ("incremental-use", incremental_figure)]:
        fig = draw(table)
        fig.savefig(directory / f"{name}.png", dpi=180, metadata={"Software": None})
        plt.close(fig)


if __name__ == "__main__":
    save_figures(pd.read_csv("data/study_summary.csv"), Path("figures"))
