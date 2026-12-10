"""Experiment runner: load, advise, and execute every configuration (Section III-D/E of the paper).

  python runner.py load     --engine mysql --scale S
  python runner.py advise   --engine mysql --scale S      # C1, C2, MBX and ablations (S); candidate ranking (L)
  python runner.py evaluate --engine mysql --scale S      # 3 runs x N operations per configuration and mix
Results go to analysis/out/ ; each step can be resumed.
"""
import argparse
import csv
import json
import os
import random
import sys
import time

import config
import olist
import workload as W
from advisor import Estimator, Harness, c2, candidates, first_scores, mbx
from engines import digest, engine, timed

MIXES = ["R95", "R50"]


def out(*parts):
    os.makedirs(config.OUT_DIR, exist_ok=True)
    return os.path.join(config.OUT_DIR, "_".join(parts))


def log(*a):
    msg = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(msg, flush=True)


# ---------------------------------------------------------------- load
def load(eng_name, scale, ol, force=False):
    e = engine(eng_name, scale)
    if force or not e.loaded():
        t = time.time()
        log("loading", eng_name, scale)
        e.load(ol)
        log("loaded in %.0f s" % (time.time() - t))
    e.drop_all()
    info = dict(engine=eng_name, scale=scale, version=e.version(), counts=e.counts(), data_bytes=e.data_size())
    json.dump(info, open(out("data", eng_name, scale + ".json"), "w"), indent=1)
    log(info)
    e.close()


# ---------------------------------------------------------------- advise
def advise(eng_name, scale, ol):
    e = engine(eng_name, scale)
    D = json.load(open(out("data", eng_name, scale + ".json")))["data_bytes"]
    cands = candidates(eng_name)
    h = Harness(e, cands, W.read_params(ol, scale), W.write_params(ol, scale), log=log)
    t0 = time.time()
    log("building %d candidates hidden (%s, %s)" % (len(cands), eng_name, scale))
    h.build_all()
    t_build = time.time() - t0
    res = dict(engine=eng_name, scale=scale, data_bytes=D, build_seconds=t_build, configs={}, traces={}, first_scores={},
               advisor_seconds={})
    for mix in MIXES:
        t1 = time.time()
        res["first_scores"][mix] = {c.label(): s for c, s in first_scores(h, mix).items()}
        if scale == "S":
            cf = {"C0": [], "C1": sorted(c.label() for c in cands if len(c.cols) == 1)}
            est = Estimator(h)
            for b in config.BUDGETS:
                B = b * D
                tr = []
                cf["C3@%d" % round(b * 100)] = sorted(c.label() for c in mbx(h, mix, B, trace=tr))
                res["traces"]["%s C3@%d" % (mix, round(b * 100))] = tr
                cf["A1@%d" % round(b * 100)] = sorted(c.label() for c in mbx(h, mix, B, lam=0.0))
                cf["A3@%d" % round(b * 100)] = sorted(c.label() for c in mbx(h, mix, B, safeguard=False))
                cf["C2@%d" % round(b * 100)] = sorted(c.label() for c in c2(est, mix, B))
            cf["A2"] = sorted(c.label() for c in mbx(h, mix, None))
            res["configs"][mix] = cf
            for k, v in cf.items():
                log("  %s %-6s %s" % (mix, k, v))
        res["advisor_seconds"][mix] = time.time() - t1
    res["timings_measured"] = h.n_timings
    h.save(out("harness", eng_name, scale + ".json"))
    json.dump(res, open(out("advice", eng_name, scale + ".json"), "w"), indent=1)
    e.drop_all()
    e.close()
    log("advice done in %.0f s" % (time.time() - t0))


# ---------------------------------------------------------------- evaluate
def configs_for(eng_name, scale, mix):
    """Index sets per configuration. Scale L reuses the sets chosen on S (RQ4)."""
    s = json.load(open(out("advice", eng_name, "S.json")))["configs"][mix]
    if scale == "S":
        return s
    return {k: v for k, v in s.items() if k in ("C0", "C1") or k.startswith("C3@")}


def evaluate(eng_name, scale, ol):
    e = engine(eng_name, scale)
    by_label = {c.label(): c for c in candidates(eng_name)}
    rp = W.read_params(ol, scale)
    n_ops = config.OPS_PER_RUN[scale]
    done_path = out("done", eng_name, scale + ".txt")
    done = set(open(done_path).read().split()) if os.path.exists(done_path) else set()
    for mix in MIXES:
        cf = configs_for(eng_name, scale, mix)
        sets = {}
        for k, v in cf.items():  # identical index sets are executed once
            sets.setdefault(tuple(v), []).append(k)
        seq = W.sequence(ol, scale, mix, n_ops)
        ops_file = out("ops", eng_name, scale, mix + ".csv")
        sum_file = out("runs", eng_name, scale, mix + ".csv")
        for run in range(config.RUNS):
            order = sorted(sets)
            random.Random("%d-%d-%s" % (config.SEED, run, mix)).shuffle(order)
            for key in order:
                tag = "%s|%d|%s" % (mix, run, "+".join(sets[key]))
                if tag in done:
                    continue
                idx = [by_label[l] for l in key]
                e.drop_all()
                t0 = time.time()
                for c in idx:
                    e.create_index(c, hidden=False)
                build_s = time.time() - t0
                sizes = e.index_sizes(idx)
                e.clear_plan_cache()
                for q in W.READS:
                    for p in rp[q][:config.READ_WARMUP]:
                        e.read(q, p)
                rows, ulog, total = [], [], 0.0
                for i, (op, p) in enumerate(seq):
                    if op in W.READS:
                        ms, r = timed(e.read, op, p)
                        d, n = digest(r), (len(r) if isinstance(r, list) else r)
                    else:
                        ulog.append(e.before_write(op, p))
                        ms, _ = timed(e.write, op, p)
                        d, n = "", ""
                    total += ms
                    rows.append([eng_name, scale, mix, run, i, op, round(ms, 4), d, n])
                e.undo(ulog)
                new = not os.path.exists(ops_file)
                with open(ops_file, "a", newline="") as f:
                    w = csv.writer(f)
                    if new:
                        w.writerow(["engine", "scale", "mix", "configs", "run", "i", "op", "ms", "digest", "n"])
                    w.writerows([r[:3] + ["+".join(sets[key])] + r[3:] for r in rows])
                new = not os.path.exists(sum_file)
                with open(sum_file, "a", newline="") as f:
                    w = csv.writer(f)
                    if new:
                        w.writerow(["engine", "scale", "mix", "configs", "run", "n_indexes", "index_bytes", "build_s", "total_ms"])
                    w.writerow([eng_name, scale, mix, "+".join(sets[key]), run, len(idx), sum(sizes.values()),
                                round(build_s, 2), round(total, 2)])
                with open(done_path, "a") as f:
                    f.write(tag + "\n")
                done.add(tag)
                log("%s %s %s run %d %-30s %d idx %.1f MB total %.1f s" % (eng_name, scale, mix, run, "+".join(sets[key])[:30],
                                                                          len(idx), sum(sizes.values()) / 2**20, total / 1000))
    e.drop_all()
    e.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["load", "advise", "evaluate"])
    ap.add_argument("--engine", required=True, choices=["mysql", "mongodb"])
    ap.add_argument("--scale", required=True, choices=["S", "L"])
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    ol = olist.Olist()
    if a.step == "load":
        load(a.engine, a.scale, ol, a.force)
    elif a.step == "advise":
        if a.force or not os.path.exists(out("advice", a.engine, a.scale + ".json")):
            advise(a.engine, a.scale, ol)
        else:
            log("advice exists; skipped (use --force to redo)")
    else:
        evaluate(a.engine, a.scale, ol)
    sys.exit(0)
