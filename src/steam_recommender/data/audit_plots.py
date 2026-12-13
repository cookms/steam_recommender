"""Aggregate-only figures for the Pass 2 notebook and standalone audit."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def render_figures(report: dict, output_dir: Path) -> dict[str, Path]:
    """Plot saved full-population histogram bins and exploratory comparisons."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False,
                         "axes.spines.right": False, "figure.dpi": 120})
    paths = {}

    def save(name, figure):
        path = output_dir / f"{name}.png"
        figure.savefig(path, bbox_inches="tight")
        plt.close(figure)
        paths[name] = path

    for name, fields, shape in [
        ("user_activity", [("user_activity.owned_games", "Owned games per user", "games"),
                           ("user_activity.played", "Played games per user", "games"),
                           ("user_activity.lifetime", "Lifetime playtime per user", "minutes"),
                           ("user_activity.recent", "Known recent playtime per user", "minutes")],
         (2, 2)),
        ("item_activity", [("item_activity.owners", "Owners per game", "users"),
                           ("item_activity.players", "Players per game", "users"),
                           ("item_activity.lifetime", "Lifetime playtime per game", "minutes")],
         (1, 3)),
    ]:
        figure, axes = plt.subplots(*shape, figsize=(12, 7 if shape[0] == 2 else 3.8))
        for axis, (key, title, unit) in zip(np.ravel(axes), fields, strict=True):
            summary = report["activity"][key]
            histogram = summary["histogram"]
            if histogram:
                edges = np.asarray(histogram["edges"])
                axis.bar(edges[:-1], histogram["counts"], width=np.diff(edges),
                         align="edge", color="#267b9b", edgecolor="white", linewidth=.25)
            axis.set(title=title, xlabel=f"log(1 + {unit})", ylabel="Entities")
            axis.text(.97, .95, f"N={summary['count']:,}\nzero={summary['zero_count']:,}",
                      transform=axis.transAxes, ha="right", va="top")
        figure.suptitle("Full audited population; zeros included", fontsize=13)
        figure.tight_layout()
        save(name, figure)

    figure, axes = plt.subplots(1, 2, figsize=(12, 4))
    engagement = report["engagement"]
    names = ["never_played", "low_playtime", "moderate_playtime", "high_playtime"]
    denominator = engagement["total_owned"]
    percentages = [100*engagement[name]/denominator if denominator else 0 for name in names]
    bars = axes[0].bar(["Zero", "Low", "Moderate", "High"], percentages,
                       color=["#9cabb2", "#57b5bf", "#267b9b", "#25485f"])
    axes[0].bar_label(bars, fmt="%.1f%%")
    axes[0].set(ylabel="% of audited ownership pairs", title="Lifetime engagement (exclusive)")
    axes[1].bar(["Recently played", "Unknown recent"],
                [engagement["recently_played"], engagement["unknown_recent"]], color="#d69a39")
    axes[1].set(title="Recent channel (overlaps lifetime bands)", ylabel="Ownership pairs")
    figure.tight_layout()
    save("ownership_engagement", figure)

    figure, axis = plt.subplots(figsize=(12, 4))
    candidates = report["strength_candidates"]
    positions = np.arange(len(candidates))
    for offset, field, label in [(-.25, "p50", "Median"), (0, "p90", "90th percentile"),
                                  (.25, "p99", "99th percentile")]:
        axis.bar(positions+offset, [row[field] or 0 for row in candidates], .25, label=label)
    axis.set_xticks(positions, [row["candidate"] for row in candidates], rotation=20, ha="right")
    axis.set(ylabel="Exploratory strength",
             title="Candidate formulas; coefficients are illustrative")
    axis.legend()
    figure.tight_layout()
    save("candidate_strengths", figure)

    users = report["settings"]["user_minimums"]
    items = report["settings"]["item_minimums"]
    matrix = np.array([
        [next(row["engaged_fraction"] or 0 for row in report["retention"]["joint_thresholds"]
              if row["minimum_played_games"] == u and row["minimum_players"] == i)
         for i in items] for u in users
    ])*100
    figure, axis = plt.subplots(figsize=(8, 4))
    plot = axis.imshow(matrix, vmin=0, vmax=100, cmap="Blues", aspect="auto")
    for r in range(len(users)):
        for c in range(len(items)):
            axis.text(c, r, f"{matrix[r,c]:.2f}%", ha="center", va="center", color="white"
                      if matrix[r, c] > 50 else "black")
    axis.set_xticks(range(len(items)), items)
    axis.set_yticks(range(len(users)), users)
    axis.set(xlabel="Minimum engaged users per item", ylabel="Minimum played games per user",
             title="Engaged pairs retained: one-pass intersection, not iterative k-core")
    figure.colorbar(plot, ax=axis, label="% of audited engaged pairs")
    figure.tight_layout()
    save("filter_retention", figure)
    return paths
