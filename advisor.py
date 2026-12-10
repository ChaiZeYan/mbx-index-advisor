"""Candidate generation, the measurement harness, the MBX advisor (Algorithm 1) and the C2 baseline."""
import json
import math
import os

import config
import workload as W
from engines import Candidate, timed


# ---------------------------------------------------------------- candidates (Section III-E-2)
def candidates(engine_name):
    """Single-attribute candidates for every attribute of every access path, plus one two-attribute candidate
    in equality-sort-range order when an access path has two or more attributes. Each remembers its queries."""
    src = {}
    for q, paths in W.SPEC["access_paths"][engine_name].items():
        for a in paths:
            attrs = a.get("eq", []) + a.get("sort", []) + a.get("range", [])
            for x in attrs:
                src.setdefault(Candidate(a["table"], [x]), set()).add(q)
            if len(attrs) >= 2:
                src.setdefault(Candidate(a["table"], attrs[:2]), set()).add(q)
    return {c: sorted(v) for c, v in sorted(src.items())}


def tables_of(engine_name, q):
    return {a["table"] for a in W.SPEC["access_paths"][engine_name][q]}


def reads_on(h, c):
    """Every read that touches the candidate's table: a new index can change the plan of any of them,
    not only of the queries the candidate was derived from."""
    return [q for q in W.READS if c.table in tables_of(h.e.name, q)]


def trimmed_mean(xs, drop):
    xs = sorted(xs)
    k = max(1, int(math.ceil(len(xs) * drop))) if drop else 0
    xs = xs[:len(xs) - k] if k else xs
    return sum(xs) / len(xs)


# ---------------------------------------------------------------- measurement harness (Section III-E-3)
class Harness:
    """Builds every candidate hidden, measures write cost and size, and times reads for any visible set.

    t(q, S) is memoised by the indexes of S on the tables q reads, so measurements are shared between
    budgets, mixes and the ablations."""

    def __init__(self, eng, cands, read_params, write_params, log=print, cache_file=None):
        self.e, self.cands, self.rp, self.wp, self.log = eng, cands, read_params, write_params, log
        self.visible = set()
        self.t, self.ref = {}, {}
        self.cache_file = cache_file
        self.dc, self.size = {}, {}
        self.n_timings = 0

    # ---- set up
    def build_all(self):
        """Build every candidate hidden; time each affected write 200 times before and after the build."""
        self.e.drop_all()
        touch = W.SPEC["writes_touch"][self.e.name]
        for c in self.cands:
            affected = [w for w in W.WRITES if c.table in touch[w]]
            before = {w: self.time_writes(w) for w in affected}
            self.e.create_index(c, hidden=True)
            after = {w: self.time_writes(w) for w in affected}
            self.dc[c] = {w: max(0.0, after[w] - before[w]) if w in affected else 0.0 for w in W.WRITES}
            self.log("  built %-55s dc=%s" % (c.label(), {w: round(v, 4) for w, v in self.dc[c].items()}))
        self.size = self.e.index_sizes(list(self.cands))

    def time_writes(self, w):
        ts, log = [], []
        for p in self.wp[w]:
            log.append(self.e.before_write(w, p))
            ms, _ = timed(self.e.write, w, p)
            ts.append(ms)
        self.e.undo(log)
        return trimmed_mean(ts, config.WRITE_TRIM)

    # ---- visibility
    def show(self, target):
        target = set(target)
        for c in self.visible - target:
            self.e.set_visible(c, False)
        for c in target - self.visible:
            self.e.set_visible(c, True)
        self.visible = target

    def key(self, q, S):
        tabs = tables_of(self.e.name, q)
        return (q, frozenset(c for c in S if c.table in tabs))

    def t_q(self, q, S):
        """Mean time (ms) of read q with exactly the indexes S visible: 3 untimed warm-up runs, then 10 timed runs
        with different parameters; the slowest timed run is dropped."""
        k = self.key(q, S)
        if k in self.t:
            return self.t[k]
        self.show(k[1])
        self.e.clear_plan_cache()
        ps = self.rp[q]
        for p in ps[:config.READ_WARMUP]:
            self.e.read(q, p)
        ts, res = [], []
        for p in ps:
            ms, r = timed(self.e.read, q, p)
            ts.append(ms)
            res.append(r)
        ref = self.ref.setdefault(q, res)  # results must not depend on the index set
        if res != ref:
            raise RuntimeError("result changed with index set %s for %s" % (sorted(x.label() for x in S), q))
        ts.sort()
        self.t[k] = sum(ts[:-1]) / (len(ts) - 1)
        self.n_timings += 1
        return self.t[k]

    def save(self, path):
        json.dump(dict(size={c.label(): s for c, s in self.size.items()},
                       dc={c.label(): v for c, v in self.dc.items()},
                       sources={c.label(): v for c, v in self.cands.items()},
                       timings=[[q, sorted(c.label() for c in S), v] for (q, S), v in self.t.items()]),
                  open(path, "w"), indent=1)


# ---------------------------------------------------------------- MBX (Algorithm 1)
def mbx(h, mix, budget, lam=config.LAMBDA, safeguard=True, trace=None):
    """Greedy selection by measured net benefit per byte. budget in bytes (None = unlimited)."""
    f = W.freq(mix)
    B = math.inf if budget is None else budget
    wterm = {c: sum(f[w] * h.dc[c][w] for w in W.WRITES) for c in h.cands}

    def score(c, S):
        gain = sum(f[q] * (h.t_q(q, S) - h.t_q(q, S | {c})) for q in reads_on(h, c))
        return (gain - lam * wterm[c]) / h.size[c]

    S, used, R = frozenset(), 0, set(h.cands)
    while True:
        feas = [c for c in R if used + h.size[c] <= B]
        if not feas:
            break
        sc = {c: score(c, S) for c in feas}
        best = max(feas, key=lambda c: (sc[c], c.label()))
        if trace is not None:
            trace.append(dict(step=len(S) + 1, scores={c.label(): sc[c] for c in feas}, pick=best.label() if sc[best] > 0 else None))
        if sc[best] <= 0:
            break
        S, used = S | {best}, used + h.size[best]
        R = {c for c in feas if sc[c] > 0 and c != best} | {c for c in R if c not in feas}
    if safeguard:
        def net(X):
            return sum(f[q] * (h.t_q(q, frozenset()) - h.t_q(q, X)) for q in W.READS) - lam * sum(wterm[c] for c in X)
        singles = [c for c in h.cands if h.size[c] <= B]
        if singles:
            c1 = max(singles, key=lambda c: (net(frozenset([c])), c.label()))
            if net(frozenset([c1])) > net(S):
                S = frozenset([c1])
    return S


def first_scores(h, mix, lam=config.LAMBDA):
    """Score of every candidate on an empty set (used for the S-versus-L ranking, RQ4)."""
    f = W.freq(mix)
    out = {}
    for c in h.cands:
        gain = sum(f[q] * (h.t_q(q, frozenset()) - h.t_q(q, frozenset([c]))) for q in reads_on(h, c))
        out[c] = (gain - lam * sum(f[w] * h.dc[c][w] for w in W.WRITES)) / h.size[c]
    return out


# ---------------------------------------------------------------- C2: estimate-based greedy
class Estimator:
    """Optimiser estimates: MySQL EXPLAIN FORMAT=JSON query_cost; MongoDB keys + documents examined."""

    def __init__(self, h):
        self.h, self.memo = h, {}

    def est(self, q, S):
        k = self.h.key(q, S)
        if k not in self.memo:
            self.h.show(k[1])
            self.h.e.clear_plan_cache()
            ps = self.h.rp[q]
            self.memo[k] = sum(self.h.e.explain_cost(q, p) for p in ps) / len(ps)
        return self.memo[k]


def c2(est, mix, budget):
    h, f = est.h, W.freq(mix)
    S, used, R = frozenset(), 0, set(h.cands)
    while True:
        feas = [c for c in R if used + h.size[c] <= budget]
        if not feas:
            break
        sc = {c: sum(f[q] * (est.est(q, S) - est.est(q, S | {c})) for q in reads_on(h, c)) / h.size[c] for c in feas}
        best = max(feas, key=lambda c: (sc[c], c.label()))
        if sc[best] <= 0:
            break
        S, used = S | {best}, used + h.size[best]
        R = set(feas) - {best}
    return S
