"""Draws Fig. 1 (architecture) and Fig. 2 (workflow) of the paper at their printed size.

Both figures are drawn for one IEEE column (3.4 in wide) in Times New Roman, so every label
prints at 8 pt. Plain black outlines on white, as in the IEEE conference template.
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Rectangle

import config

plt.rcParams.update({"font.family": "Times New Roman", "font.size": 8, "mathtext.fontset": "stix"})
INK = "black"
SHADE = "#f2f2f2"   # very light grey, only for the advisor container


def box(ax, x, y, w, h, title, body="", fill="white", lw=0.8, size=8):
    """A box with a bold title line and plain body lines, centred. Stops if a text does not fit the box."""
    ax.add_patch(Rectangle((x, y), w, h, lw=lw, ec=INK, fc=fill))
    lines = [(title, "bold")] + [(t, "normal") for t in body.split("\n") if t]
    step = 0.128
    y0 = y + h / 2 + step * (len(lines) - 1) / 2
    for i, (t, weight) in enumerate(lines):
        tx = ax.text(x + w / 2, y0 - i * step, t, ha="center", va="center", weight=weight, fontsize=size)
        tw = tx.get_window_extent(ax.figure.canvas.get_renderer()).width / ax.figure.dpi
        if tw > w - 0.04 or len(lines) * step > h:
            raise SystemExit("text does not fit its box: %r (%.2f in, box %.2f in)" % (t, tw, w))


def arrow(ax, a, b, both=False, rad=0.0, lw=0.8):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="<|-|>" if both else "-|>", mutation_scale=7, color=INK,
                                 lw=lw, shrinkA=0, shrinkB=0, connectionstyle="arc3,rad=%s" % rad))


def architecture(path):
    W, H = 3.4, 3.75
    fig = plt.figure(figsize=(W, H))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    L, R, cw = 0.05, 1.83, 1.42          # left and right column x, column width
    # row 1: inputs
    box(ax, L, 3.20, cw, 0.50, "Logical workload", "8 reads and 3 writes,\nR95 and R50 weights")
    box(ax, R, 3.20, cw, 0.50, "Olist e-commerce data", "9 CSV files; scale S (1 copy)\nand scale L (10 copies)")
    # row 2: translation and loading
    box(ax, L, 2.50, cw, 0.46, "Query templates", "SQL (PyMySQL) and\nMQL (PyMongo)")
    box(ax, R, 2.50, cw, 0.46, "Data loaders", "9 tables (relational) and\norder documents (embedded)")
    arrow(ax, (L + cw / 2, 3.20), (L + cw / 2, 2.96))
    arrow(ax, (R + cw / 2, 3.20), (R + cw / 2, 2.96))
    # row 3: advisor (left) and engines (right)
    ax.add_patch(Rectangle((L, 0.78), cw, 1.50, lw=0.8, ec=INK, fc=SHADE, ls=(0, (3, 1.5))))
    ax.text(L + cw / 2, 2.15, "MBX advisor (Python 3.13)", ha="center", va="center", weight="bold")
    bx, bw = L + 0.06, cw - 0.12
    box(ax, bx, 1.70, bw, 0.33, "1. Candidate generation", "single + ESR composite")
    box(ax, bx, 1.27, bw, 0.33, "2. Measurement harness", "build, toggle, time, size")
    box(ax, bx, 0.86, bw, 0.33, "3. Greedy selection", "budget B, re-measure")
    arrow(ax, (L + cw / 2, 1.70), (L + cw / 2, 1.60))
    arrow(ax, (L + cw / 2, 1.27), (L + cw / 2, 1.19))
    arrow(ax, (L + cw / 2, 2.50), (L + cw / 2, 2.28))
    my, mo = 1.66, 0.86                   # bottom of the MySQL and MongoDB boxes
    box(ax, R, my, cw, 0.50, "MySQL 8.4.13", "InnoDB, buffer pool 4 GB\ninvisible indexes")
    box(ax, R, mo, cw, 0.50, "MongoDB 8.0.12", "WiredTiger, cache 4 GB\nhidden indexes")
    arrow(ax, (R + cw / 2, 2.50), (R + cw / 2, my + 0.50))
    # loaders also feed MongoDB: a lane down the right edge, outside the MySQL box
    lane = R + cw + 0.08
    ax.plot([R + cw - 0.10, R + cw - 0.10, lane, lane], [2.50, 2.40, 2.40, mo + 0.25], color=INK, lw=0.8)
    arrow(ax, (lane, mo + 0.25), (R + cw, mo + 0.25))
    # harness <-> engines through one bus line
    bus = (L + cw + R) / 2
    hy = 1.27 + 0.165
    arrow(ax, (bx + bw, hy), (bus, hy), both=True)
    ax.plot([bus, bus], [my + 0.25, mo + 0.25], color=INK, lw=0.8)
    arrow(ax, (bus, my + 0.25), (R, my + 0.25))
    arrow(ax, (bus, mo + 0.25), (R, mo + 0.25))
    # row 4: outputs
    box(ax, L, 0.05, lane - L, 0.50, "Outputs (JSON / CSV)",
        "index set per engine, budget and mix; measured Δt, Δc, s(i)\n"
        "per candidate; operation latencies and result digests")
    arrow(ax, (L + cw / 2, 0.78), (L + cw / 2, 0.55))
    fig.savefig(path, dpi=600)
    plt.close(fig)


def workflow(path):
    W, H = 3.4, 2.28
    fig = plt.figure(figsize=(W, H))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    bw, bh, gap, x0 = 1.02, 0.60, 0.14, 0.03
    xs = [x0 + i * (bw + gap) for i in range(3)]
    top = [("1. Set up", "local servers,\n4 GB cache each"),
           ("2. Load data", "scales S and L,\nboth engines"),
           ("3. Advise (on S)", "C2, MBX, ablations\nfor each budget")]
    bottom = [("4. Build indexes", "drop old indexes,\ncreate set, warm up"),
              ("5. Run workload", "R95 or R50 mix,\ntime each op,\nundo writes"),
              ("6. Analyse", "medians, IQR,\nWilcoxon, Spearman")]
    yt, yb = 1.62, 0.80
    for i, (t, b) in enumerate(top):
        box(ax, xs[i], yt, bw, bh, t, b)
        if i:
            arrow(ax, (xs[i - 1] + bw, yt + bh / 2), (xs[i], yt + bh / 2))
    for i, (t, b) in enumerate(bottom):
        box(ax, xs[i], yb, bw, bh, t, b)
        if i:
            arrow(ax, (xs[i - 1] + bw, yb + bh / 2), (xs[i], yb + bh / 2))
    # 3 -> 4: down from step 3, left along the gap, down into step 4
    ymid = (yt + yb + bh) / 2
    ax.plot([xs[2] + bw / 2, xs[2] + bw / 2, xs[0] + bw / 2], [yt, ymid, ymid], color=INK, lw=0.8)
    arrow(ax, (xs[0] + bw / 2, ymid), (xs[0] + bw / 2, yb + bh))
    # loop 5 -> 4
    arrow(ax, (xs[1] + bw / 2, yb), (xs[0] + bw / 2, yb), rad=-0.35)
    ax.text(W / 2, 0.20, "Steps 4 and 5 repeat for every engine, scale, mix and configuration,\n"
            "three runs each, in random order.", ha="center", va="center", fontsize=8, style="italic")
    fig.savefig(path, dpi=600)
    plt.close(fig)


if __name__ == "__main__":
    d = os.path.join(config.HERE, "analysis", "figures")
    os.makedirs(d, exist_ok=True)
    architecture(os.path.join(d, "fig1_architecture.png"))
    workflow(os.path.join(d, "fig2_workflow.png"))
    print("written to", d)
