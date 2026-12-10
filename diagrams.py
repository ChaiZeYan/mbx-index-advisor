"""Draws Fig. 1 (architecture) and Fig. 2 (workflow) of the paper as they were actually built and run."""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

import config

plt.rcParams.update({"font.family": "serif", "font.size": 11})
BLUE, ORANGE, GREEN, GOLD, PURPLE = "#1f3a5f", "#a0522d", "#2e7d32", "#8a6d00", "#5e3f9e"
FILL = {"blue": "#eef3f8", "orange": "#fdf1e6", "green": "#e9f4ea", "gold": "#fdf6dc", "purple": "#f3eef8",
        "white": "white"}


def box(ax, x, y, w, h, text, edge=BLUE, fill="white", size=11, weight="normal", va="center"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.12", lw=1.8, ec=edge,
                                fc=FILL[fill]))
    ty = y + h / 2 if va == "center" else y + h - 0.32
    ax.text(x + w / 2, ty, text, ha="center", va="center", fontsize=size, weight=weight, linespacing=1.25)


def arrow(ax, a, b, color="#333333", style="-|>", rad=0.0, lw=1.6):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle=style, mutation_scale=14, color=color, lw=lw,
                                 connectionstyle="arc3,rad=%s" % rad, shrinkA=2, shrinkB=2))


def architecture(path):
    fig, ax = plt.subplots(figsize=(12.5, 7.6))
    ax.set_xlim(0, 16.6)
    ax.set_ylim(0, 10)
    ax.axis("off")
    box(ax, 0.2, 7.0, 3.3, 2.3, "Logical workload spec\n(workload.json)\n8 reads, 3 writes,\nweights for R95 / R50,\naccess paths", fill="blue", size=10.5)
    box(ax, 0.2, 3.7, 3.3, 2.3, "Olist e-commerce data\n(9 CSV files)\nscale S = 1 copy\nscale L = 10 copies", fill="blue", size=10.5)
    box(ax, 4.2, 7.6, 3.1, 1.5, "SQL templates\n(MySQL, PyMySQL)", edge=ORANGE, fill="orange")
    box(ax, 4.2, 5.6, 3.1, 1.5, "MQL templates\n(MongoDB, PyMongo)", edge=GREEN, fill="green")
    box(ax, 4.2, 3.4, 3.1, 1.6, "Loaders\nrelational (9 tables) +\ndocument (orders embed\nitems, payments, review)", size=9.3)
    # advisor
    ax.add_patch(FancyBboxPatch((7.85, 2.9), 4.1, 6.6, boxstyle="round,pad=0,rounding_size=0.15", lw=1.8, ec=GOLD,
                                fc=FILL["gold"]))
    ax.text(9.9, 9.1, "MBX advisor (Python 3.13)", ha="center", va="center", weight="bold", fontsize=10.5)
    box(ax, 8.25, 7.3, 3.3, 1.3, "1 Candidate generator\nsingle + ESR composite", size=10)
    box(ax, 8.25, 5.4, 3.3, 1.5, "2 Measurement harness\nbuild hidden, toggle,\ntime reads and writes", size=10)
    box(ax, 8.25, 3.6, 3.3, 1.4, "3 Scorer + greedy\nselector (budget B)", size=10)
    arrow(ax, (9.9, 7.3), (9.9, 6.9))
    arrow(ax, (9.9, 5.4), (9.9, 5.0))
    ax.text(9.9, 3.15, "loop: re-measure after each pick", ha="center", style="italic", color=GOLD, fontsize=9.5)
    box(ax, 13.1, 6.6, 3.3, 2.5, "MySQL 8.4.13\nlocal server, InnoDB\nbuffer pool 4 GB\ninvisible indexes", edge=ORANGE, fill="orange", size=10.5)
    box(ax, 13.1, 3.3, 3.3, 2.5, "MongoDB 8.0.12\nlocal server, WiredTiger\ncache 4 GB\nhidden indexes", edge=GREEN, fill="green", size=10.5)
    box(ax, 3.4, 0.2, 9.3, 1.6, "Outputs (JSON / CSV): chosen index set per engine, budget and mix;\n"
        "measured Δt, Δc and size per index; per-operation latencies and result digests",
        edge=PURPLE, fill="purple", size=9.3)
    # flows
    arrow(ax, (3.5, 8.4), (4.2, 8.35))
    arrow(ax, (3.5, 7.6), (4.2, 6.5))
    arrow(ax, (3.5, 4.8), (4.2, 4.4))
    arrow(ax, (7.3, 8.35), (8.25, 7.95))
    arrow(ax, (7.3, 6.35), (8.25, 6.15))
    arrow(ax, (11.55, 6.35), (13.1, 7.6))
    arrow(ax, (11.55, 5.9), (13.1, 4.7))
    ax.text(12.15, 7.7, "build /\ntoggle /\ntime", ha="center", fontsize=9, style="italic", color="#444444")
    ax.plot([5.75, 5.75, 12.75, 12.75], [3.4, 2.55, 2.55, 8.6], color="#888888", lw=1.4)
    arrow(ax, (12.75, 8.6), (13.1, 8.6), color="#888888", lw=1.4)
    arrow(ax, (12.75, 3.8), (13.1, 3.8), color="#888888", lw=1.4)
    ax.text(7.2, 2.25, "load the same data into both engines", ha="center", fontsize=9.5, style="italic", color="#555555")
    arrow(ax, (9.9, 2.9), (9.9, 1.8))
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def workflow(path):
    fig, ax = plt.subplots(figsize=(14, 4.2))
    ax.set_xlim(0, 19.4)
    ax.set_ylim(0, 6)
    ax.axis("off")
    steps = [("1 Setup\nlocal servers,\n4 GB buffer pool\n/ cache", "blue"),
             ("2 Load data\nS and L scale,\nboth engines", "blue"),
             ("3 Advise (S)\nbuild hidden, measure;\nC2, C3 + ablations\nper budget", "gold"),
             ("4 Build config\ndrop all, create\nC0 / C1 / C2 / C3 /\nA1-A3, warm up", "gold"),
             ("5 Run workload\nR95 or R50 sequence,\ntime every op,\nundo writes", "gold"),
             ("6 Analyse\nmedians, IQR,\nWilcoxon, Spearman,\nresult digests", "purple")]
    w, gap, x0 = 2.95, 0.3, 0.1
    for i, (t, c) in enumerate(steps):
        x = x0 + i * (w + gap)
        box(ax, x, 2.6, w, 2.6, t, fill=c, size=9.8)
        if i:
            arrow(ax, (x - gap, 3.9), (x, 3.9))
    xs = lambda i: x0 + i * (w + gap)
    arrow(ax, (xs(4) + w * 0.6, 2.6), (xs(3) + w * 0.4, 2.6), color=GOLD, rad=-0.45)
    ax.text(9.7, 1.0, "repeat steps 4-5 for every engine × scale × mix × configuration "
            "(budgets 5, 10, 25, 50 %, unlimited) × 3 runs in random order",
            ha="center", color=GOLD, fontsize=10.5)
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    d = os.path.join(config.HERE, "analysis", "figures")
    os.makedirs(d, exist_ok=True)
    architecture(os.path.join(d, "fig1_architecture.png"))
    workflow(os.path.join(d, "fig2_workflow.png"))
    print("written to", d)
