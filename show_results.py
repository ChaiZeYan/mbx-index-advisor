"""Print the result tables of the paper (Tables VII-X, index sizes, correctness) from the CSV files written by analysis.py."""
import csv
import os
import sys

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "analysis", "out")
rows = lambda f: list(csv.DictReader(open(os.path.join(OUT, f), encoding="utf-8")))
part = sys.argv[1] if len(sys.argv) > 1 else "all"


def rq1(scale, mix):
    print("\n--- Total workload time, scale %s, mix %s (median of 3 runs) ---" % (scale, mix))
    print("%-7s %-4s %10s %9s %9s %10s %9s %9s" % ("config", "bud", "MySQL s", "MySQL MB", "MySQL %", "MongoDB s", "Mongo MB", "Mongo %"))
    r = [x for x in rows("rq1_total_time.csv") if x["scale"] == scale and x["mix"] == mix]
    cfgs = []
    for x in r:
        if x["config"] not in cfgs and not x["config"].startswith(("A1", "A3")):
            cfgs.append(x["config"])
    for c in cfgs:
        a = {x["engine"]: x for x in r if x["config"] == c}
        cell = lambda e, k: a[e][k] if e in a else "-"
        print("%-7s %-4s %10s %9s %9s %10s %9s %9s" % (c.split("@")[0], (c.split("@")[1] + "%") if "@" in c else "-",
              cell("mysql", "time_s_median"), cell("mysql", "index_mb"), cell("mysql", "change_vs_C0_pct"),
              cell("mongodb", "time_s_median"), cell("mongodb", "index_mb"), cell("mongodb", "change_vs_C0_pct")))


if part in ("all", "S"):
    rq1("S", "R95")
    rq1("S", "R50")
if part in ("all", "L"):
    rq1("L", "R95")
    rq1("L", "R50")
if part in ("all", "other"):
    print("\n--- Index size of the same logical index (scale S) ---")
    for x in rows("rq3_index_sizes.csv"):
        print("  %-32s MySQL %6.2f MB  MongoDB %6.2f MB  ratio %5.2f" % (x["logical_index"], float(x["mysql_mb"]), float(x["mongodb_mb"]), float(x["ratio"])))
    print("\n--- Rank agreement S vs L (Spearman) ---")
    for x in rows("rq4_rank_agreement.csv"):
        print("  %-8s %s  rho = %s  p = %s  top-5 overlap %s of 5" % (x["engine"], x["mix"], x["spearman_rho"], x["p"], x["top5_overlap"]))
    print("\n--- Correctness: result digests compared ---")
    for x in rows("correctness.csv"):
        print("  %-8s %s %s  reads checked %5s  mismatches %s" % (x["engine"], x["scale"], x["mix"], x["reads_checked"], x["mismatches"]))
