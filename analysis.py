"""Turn analysis/out/*.csv|json into the tables (CSV) and figures (PNG) used in Section IV of the paper.

  python analysis.py
"""
import csv
import json
import os
from collections import defaultdict

import numpy as np

import config
import workload as W
from stats import iqr, spearman, wilcoxon

O = lambda *p: os.path.join(config.OUT_DIR, *p)
ENG = [("mysql", "MySQL"), ("mongodb", "MongoDB")]
MIXES = ["R95", "R50"]
BUD = [round(b * 100) for b in config.BUDGETS]


def jload(name):
    p = O(name)
    return json.load(open(p)) if os.path.exists(p) else None


def ops(eng, scale, mix):
    """{config: {run: [(op, ms, digest)]}} with shared runs expanded to every configuration id."""
    p = O("ops_%s_%s_%s.csv" % (eng, scale, mix))
    res = defaultdict(lambda: defaultdict(list))
    if not os.path.exists(p):
        return res
    for r in csv.DictReader(open(p)):
        for cid in r["configs"].split("+"):
            res[cid][int(r["run"])].append((r["op"], float(r["ms"]), r["digest"], int(r["i"])))
    return res


def runs(eng, scale, mix):
    p = O("runs_%s_%s_%s.csv" % (eng, scale, mix))
    res = defaultdict(list)
    if os.path.exists(p):
        for r in csv.DictReader(open(p)):
            for cid in r["configs"].split("+"):
                res[cid].append(r)
    return res


def write_csv(name, header, rows):
    with open(O(name), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print("wrote", name, len(rows), "rows")


def total_s(op_runs):
    return [sum(x[1] for x in v) / 1000 for _, v in sorted(op_runs.items())]


def per_op_median(op_runs):
    arr = np.array([[x[1] for x in v] for _, v in sorted(op_runs.items())])
    return np.median(arr, axis=0)


def order_key(cid):
    base, _, b = cid.partition("@")
    return (int(b) if b else -1, base)


def main():
    summary = {}
    # ------------------------------------------------ correctness
    corr = []
    for scale in ("S", "L"):
        for mix in MIXES:
            dig = {}
            for eng, _ in ENG:
                o = ops(eng, scale, mix)
                per_i = defaultdict(set)
                for cid, rr in o.items():
                    for v in rr.values():
                        for op, ms, d, i in v:
                            if d:
                                per_i[i].add(d)
                within = sum(len(s) > 1 for s in per_i.values())
                dig[eng] = {i: next(iter(s)) for i, s in per_i.items() if len(s) == 1}
                corr.append([eng, scale, mix, len(per_i), within])
            common = set(dig["mysql"]) & set(dig["mongodb"])
            cross = sum(dig["mysql"][i] != dig["mongodb"][i] for i in common)
            corr.append(["both", scale, mix, len(common), cross])
    write_csv("correctness.csv", ["engine", "scale", "mix", "reads_checked", "mismatches"], corr)

    # ------------------------------------------------ RQ1 total time
    rq1, wil = [], []
    for eng, _ in ENG:
        for scale in ("S", "L"):
            for mix in MIXES:
                o, rs = ops(eng, scale, mix), runs(eng, scale, mix)
                if "C0" not in o:
                    continue
                base = float(np.median(total_s(o["C0"])))
                for cid in sorted(o, key=order_key):
                    t = total_s(o[cid])
                    rows = rs[cid]
                    mb = float(np.median([float(r["index_bytes"]) for r in rows])) / 2**20
                    n_idx = int(rows[0]["n_indexes"])
                    med = float(np.median(t))
                    rq1.append([eng, scale, mix, cid, cid.partition("@")[2] or "-", n_idx, round(med, 3), round(iqr(t), 3),
                                round(mb, 2), round(100 * (med - base) / base, 1)])
                if scale == "S":  # Wilcoxon: C3 against every other configuration at the same budget
                    for b in BUD:
                        c3 = "C3@%d" % b
                        if c3 not in o:
                            continue
                        x = per_op_median(o[c3])
                        for other in ["C0", "C1", "C2@%d" % b, "A1@%d" % b, "A3@%d" % b, "A2"]:
                            if other not in o:
                                continue
                            y = per_op_median(o[other])
                            r = wilcoxon(x, y)
                            wil.append([eng, mix, b, other, r["n"], round(r["W"], 1), round(r["z"], 3), "%.3g" % r["p"],
                                        round(float(np.median(x - y)), 4), round(float(x.sum() - y.sum()) / 1000, 3)])
    write_csv("rq1_total_time.csv", ["engine", "scale", "mix", "config", "budget_pct", "n_indexes", "time_s_median",
                                     "time_s_iqr", "index_mb", "change_vs_C0_pct"], rq1)
    write_csv("wilcoxon_C3_vs_others.csv", ["engine", "mix", "budget_pct", "other", "n_nonzero", "W_plus", "z", "p",
                                            "median_diff_ms", "total_diff_s"], wil)

    # ------------------------------------------------ RQ2 write latency (C3 vs A1)
    rq2 = []
    for eng, _ in ENG:
        for mix in MIXES:
            o, rs = ops(eng, "S", mix), runs(eng, "S", mix)
            for b in BUD:
                for cid in ("C3@%d" % b, "A1@%d" % b):
                    if cid not in o:
                        continue
                    for w in W.WRITES:
                        ms = [x[1] for v in o[cid].values() for x in v if x[0] == w]
                        if ms:
                            rq2.append([eng, mix, b, cid.split("@")[0], int(rs[cid][0]["n_indexes"]), w, len(ms),
                                        round(float(np.median(ms)), 3), round(float(np.percentile(ms, 95)), 3)])
    write_csv("rq2_write_latency.csv", ["engine", "mix", "budget_pct", "config", "n_indexes", "write", "n", "median_ms", "p95_ms"], rq2)

    # ------------------------------------------------ per-operation latency (median, p95) for every configuration
    lat = []
    for eng, _ in ENG:
        for mix in MIXES:
            o = ops(eng, "S", mix)
            for cid in sorted(o, key=order_key):
                for op in W.OPS:
                    ms = [x[1] for v in o[cid].values() for x in v if x[0] == op]
                    if ms:
                        lat.append([eng, mix, cid, op, len(ms), round(float(np.median(ms)), 3), round(float(np.percentile(ms, 95)), 3)])
    write_csv("op_latency_S.csv", ["engine", "mix", "config", "op", "n", "median_ms", "p95_ms"], lat)

    # ------------------------------------------------ RQ3 index sizes of logically equivalent indexes
    la = W.SPEC["logical_attribute"]
    hs = {eng: jload("harness_%s_S.json" % eng) for eng, _ in ENG}
    rq3 = []
    if all(hs.values()):
        def logical(label):
            cols = label[label.index("(") + 1:-1].split(", ")
            return " + ".join(la.get(c, c) for c in cols)
        my = {logical(k): (k, v) for k, v in hs["mysql"]["size"].items()}
        mo = {logical(k): (k, v) for k, v in hs["mongodb"]["size"].items()}
        for lg in sorted(set(my) & set(mo)):
            rq3.append([lg, my[lg][0], mo[lg][0], round(my[lg][1] / 2**20, 2), round(mo[lg][1] / 2**20, 2),
                        round(my[lg][1] / mo[lg][1], 2)])
    write_csv("rq3_index_sizes.csv", ["logical_index", "mysql_index", "mongodb_index", "mysql_mb", "mongodb_mb", "ratio"], rq3)

    # ------------------------------------------------ RQ4 rank agreement and time saved on L
    rq4 = []
    for eng, _ in ENG:
        aS, aL = jload("advice_%s_S.json" % eng), jload("advice_%s_L.json" % eng)
        if not (aS and aL):
            continue
        for mix in MIXES:
            s, l = aS["first_scores"][mix], aL["first_scores"][mix]
            keys = sorted(set(s) & set(l))
            r = spearman([s[k] for k in keys], [l[k] for k in keys])
            topS = sorted(keys, key=lambda k: -s[k])[:5]
            topL = sorted(keys, key=lambda k: -l[k])[:5]
            rq4.append([eng, mix, r["n"], round(r["rho"], 3), "%.3g" % r["p"], len(set(topS) & set(topL)),
                        " | ".join(topS[:3]), " | ".join(topL[:3])])
    write_csv("rq4_rank_agreement.csv", ["engine", "mix", "n_candidates", "spearman_rho", "p", "top5_overlap",
                                         "top3_S", "top3_L"], rq4)

    # ------------------------------------------------ advisor cost
    adv = []
    for eng, _ in ENG:
        for scale in ("S", "L"):
            a = jload("advice_%s_%s.json" % (eng, scale))
            d = jload("data_%s_%s.json" % (eng, scale))
            if a:
                adv.append([eng, scale, round(a["data_bytes"] / 2**20, 1), len(jload("harness_%s_%s.json" % (eng, scale))["size"]),
                            round(a["build_seconds"], 1), round(sum(a["advisor_seconds"].values()), 1), a["timings_measured"],
                            json.dumps(d["counts"]) if d else ""])
    write_csv("advisor_cost.csv", ["engine", "scale", "data_mb", "candidates", "build_and_write_s", "selection_s",
                                   "read_timings", "row_counts"], adv)
    figures()


def figures():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "Times New Roman", "mathtext.fontset": "stix", "font.size": 8, "axes.titlesize": 8, "legend.fontsize": 8, "figure.dpi": 600})
    col = {"C2": "#ff7f0e", "C3": "#d62728", "A1": "#9467bd", "A3": "#8c564b", "C0": "#1f77b4", "C1": "#2ca02c"}
    rq1 = list(csv.DictReader(open(O("rq1_total_time.csv"))))
    # time vs budget, one figure per scale: 2 rows (engines) x 2 columns (mixes); budgets as equally spaced categories
    names = {"C0": "C0 (no index)", "C1": "C1 (all)", "C2": "C2 (estimates)", "C3": "C3 (MBX)", "A1": "A1 (λ=0)"}
    for scale in ("S", "L"):
        fig, axs = plt.subplots(2, 2, figsize=(3.4, 3.7), sharex=True)
        for i, (eng, en) in enumerate(ENG):
            for j, mix in enumerate(MIXES):
                ax = axs[i][j]
                rr = [r for r in rq1 if r["engine"] == eng and r["scale"] == scale and r["mix"] == mix]
                for base in ("C0", "C1"):
                    v = [float(r["time_s_median"]) for r in rr if r["config"] == base]
                    if v:
                        ax.axhline(v[0], color=col[base], ls="--", lw=1, label=names[base])
                for fam in ("C2", "C3", "A1"):
                    pts = sorted((int(r["budget_pct"]), float(r["time_s_median"])) for r in rr if r["config"].startswith(fam + "@"))
                    if pts:
                        ax.plot([BUD.index(p[0]) for p in pts], [p[1] for p in pts], marker="o", ms=3 if fam != "A1" else 4.5, color=col[fam],
                                mfc=col[fam] if fam != "A1" else "none",
                                label=names[fam], lw=1.2 if fam != "A1" else 0.8, ls="-" if fam != "A1" else ":")
                ax.set_xticks(range(len(BUD)), [str(b) for b in BUD])
                ax.set_title("%s, %s" % (en, mix))
                if j == 0:
                    ax.set_ylabel("Total time (s)")
                if i == 1:
                    ax.set_xlabel("Budget (% of data size)")
                ax.set_ylim(bottom=0)
        h, l = axs[0][0].get_legend_handles_labels()
        fig.legend(h, l, loc="upper center", ncol=3, frameon=False, handlelength=1.6, columnspacing=0.9, handletextpad=0.4)
        fig.tight_layout(rect=(0, 0, 1, 0.91))
        fig.savefig(O("time_vs_budget_%s.png" % scale))
        plt.close(fig)

    # write latency: C3 vs A1 median per write type under R50 at 50% budget and R95 at 50%
    rq2 = list(csv.DictReader(open(O("rq2_write_latency.csv"))))
    if rq2:
        fig, axs = plt.subplots(1, 2, figsize=(3.4, 2.1), sharey=False)
        for ax, (eng, en) in zip(axs, ENG):
            xs, labels = [], []
            k = 0
            for mix in MIXES:
                for w in W.WRITES:
                    for off, cfg in ((-0.2, "C3"), (0.2, "A1")):
                        v = [float(r["median_ms"]) for r in rq2 if r["engine"] == eng and r["mix"] == mix and r["write"] == w
                             and r["config"] == cfg and r["budget_pct"] == str(BUD[-1])]
                        if v:
                            ax.bar(k + off, v[0], 0.38, color=col[cfg], label=cfg if k == 0 else None)
                    labels.append(w)
                    k += 1
            ax.set_xticks(range(k), labels)
            for g, mix in enumerate(MIXES):      # mix name under its three write types
                ax.text(g * len(W.WRITES) + (len(W.WRITES) - 1) / 2, -0.19, mix, ha="center", va="top",
                        transform=ax.get_xaxis_transform())
            ax.set_title(en)
            ax.set_ylabel("Median write (ms)")
        h, _ = axs[0].get_legend_handles_labels()
        fig.legend(h, ["C3 (MBX)", "A1 (λ=0)"], loc="upper center", ncol=2, frameon=False)
        fig.tight_layout(rect=(0, 0, 1, 0.88))
        fig.savefig(O("write_latency.png"))
        plt.close(fig)

    # index sizes MySQL vs MongoDB
    rq3 = list(csv.DictReader(open(O("rq3_index_sizes.csv"))))
    if rq3:
        fig, ax = plt.subplots(figsize=(3.4, 2.9))
        y = np.arange(len(rq3))
        ax.barh(y - 0.2, [float(r["mysql_mb"]) for r in rq3], 0.38, label="MySQL", color="#1f77b4")
        ax.barh(y + 0.2, [float(r["mongodb_mb"]) for r in rq3], 0.38, label="MongoDB", color="#ff7f0e")
        ax.set_yticks(y, [r["logical_index"] for r in rq3])
        ax.invert_yaxis()
        ax.set_xlabel("Index size on disk (MB), scale S")
        ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.4, 1.0), ncol=2)
        fig.tight_layout()
        fig.savefig(O("index_size_compare.png"))
        plt.close(fig)

    # S vs L candidate scores
    fig, axs = plt.subplots(1, 2, figsize=(3.4, 1.9))
    for ax, (eng, en) in zip(axs, ENG):
        aS, aL = jload("advice_%s_S.json" % eng), jload("advice_%s_L.json" % eng)
        if aS and aL:
            s, l = aS["first_scores"]["R95"], aL["first_scores"]["R95"]
            keys = sorted(set(s) & set(l))
            from stats import rankdata
            rs, rl = rankdata([-s[k] for k in keys]), rankdata([-l[k] for k in keys])
            ax.scatter(rs, rl, s=8, color="#d62728")
            ax.plot([1, len(keys)], [1, len(keys)], color="grey", lw=0.6, ls="--")
            ax.set_xlabel("Rank on S (1 = best)")
            ax.set_ylabel("Rank on L (1 = best)")
            ax.set_title(en + " (R95)")
    fig.tight_layout()
    fig.savefig(O("rank_S_vs_L.png"))
    plt.close(fig)
    print("figures written")


if __name__ == "__main__":
    main()
