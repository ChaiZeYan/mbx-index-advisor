"""Logical workload: parameters are drawn from the loaded data with a fixed seed and are identical for both engines."""
import hashlib
import json
import os
import random
from datetime import datetime, timedelta

import config
import olist

SPEC = json.load(open(os.path.join(config.HERE, "workload.json"), encoding="utf-8"))
OPS = SPEC["operations"]
READS = [k for k, v in OPS.items() if v["kind"] == "read"]
WRITES = [k for k, v in OPS.items() if v["kind"] == "write"]


def freq(mix):
    return {k: v[mix] for k, v in OPS.items()}


class Params:
    def __init__(self, ol, scale, seed):
        self.ol, self.scale, self.rng = ol, scale, random.Random(seed)
        self.k = olist.copies(scale)
        self.new_counter = 0
        self.seed = seed

    def copy(self):
        return self.rng.choice(self.k)

    def day(self, d):
        return datetime(d.year, d.month, d.day)

    def make(self, op):
        r, ol, k = self.rng, self.ol, self.copy()
        if op == "Q1":
            o = r.choice(ol.orders)
            return dict(u=olist.make_id(ol.customers[o["customer_id"]]["customer_unique_id"], k))
        if op == "Q2":
            o = r.choice(ol.orders)
            d = self.day(olist.dt(o["order_purchase_timestamp"]))
            return dict(s=o["order_status"], d1=d, d2=d + timedelta(days=30))
        if op == "Q3":
            it = r.choice(ol.all_items)
            d = self.day(olist.dt(it["shipping_limit_date"])) - timedelta(days=30)
            return dict(s=olist.make_id(it["seller_id"], k), d1=d, d2=d + timedelta(days=60))
        if op == "Q4":
            d = olist.dt(r.choice(ol.orders)["order_purchase_timestamp"])
            d1 = datetime(d.year, d.month, 1)
            d2 = datetime(d.year + (d.month == 12), d.month % 12 + 1, 1)
            return dict(d1=d1, d2=d2)
        if op == "Q5":
            o = r.choice(ol.orders)
            return dict(st=ol.customers[o["customer_id"]]["customer_state"])
        if op == "Q6":
            p = r.choice(ol.all_payments)
            return dict(t=p["payment_type"], n=max(2, int(p["payment_installments"])))
        if op == "Q7":
            while True:
                c = ol.products[r.choice(ol.all_items)["product_id"]]["product_category_name"]
                if c:
                    return dict(c=c)
        if op == "Q8":
            d = self.day(olist.dt(r.choice(ol.all_reviews)["review_creation_date"])) - timedelta(days=15)
            return dict(d1=d, d2=d + timedelta(days=30))
        if op == "W1":
            self.new_counter += 1
            tag = "new-%d-%d" % (self.seed, self.new_counter)
            o = r.choice(ol.orders)
            rec = olist.order_record(ol, o, k)
            nid = hashlib.md5(tag.encode()).hexdigest()
            cid = hashlib.md5((tag + "c").encode()).hexdigest()
            uid = hashlib.md5((tag + "u").encode()).hexdigest()
            rec["order_id"], rec["status"] = nid, "created"
            rec["approved_at"] = rec["carrier_date"] = rec["delivered_date"] = None
            rec["customer"] = dict(rec["customer"], id=cid, unique_id=uid)
            n = r.randint(1, 3)
            src = rec["items"] or [olist.order_record(ol, r.choice([x for x in ol.orders if x["order_id"] in ol.items]), k)["items"][0]]
            rec["items"] = [dict(src[i % len(src)], item_id=i + 1) for i in range(n)]
            total = sum(i["price"] + i["freight"] for i in rec["items"])
            rec["payments"] = [dict(seq=1, type="credit_card", installments=r.randint(1, 10), value=total)]
            rec["review"] = None
            return dict(rec=rec)
        if op == "W2":
            o = r.choice(ol.shipped)
            return dict(o=olist.make_id(o["order_id"], k), d=olist.dt(o["order_estimated_delivery_date"]) - timedelta(days=1))
        if op == "W3":
            o = r.choice(ol.reviewed)
            old = int(ol.reviews[o["order_id"]]["review_score"])
            return dict(o=olist.make_id(o["order_id"], k), score=old % 5 + 1)
        raise ValueError(op)


def read_params(ol, scale, n=config.READ_TIMED):
    """Fixed parameter lists for the measurement harness (same for every candidate)."""
    p = Params(ol, scale, config.SEED + 7)
    return {q: [p.make(q) for _ in range(n)] for q in READS}


def write_params(ol, scale, n=config.WRITE_REPS):
    p = Params(ol, scale, config.SEED + 11)
    return {w: [p.make(w) for _ in range(n)] for w in WRITES}


def sequence(ol, scale, mix, n):
    """The random sequence of n operations of one mix, with their parameters (seed 2102)."""
    rng = random.Random("%d-%s-%s" % (config.SEED, scale, mix))
    p = Params(ol, scale, config.SEED + (1 if mix == "R95" else 2))
    f = freq(mix)
    ops = rng.choices(list(f), weights=list(f.values()), k=n)
    return [(op, p.make(op)) for op in ops]
