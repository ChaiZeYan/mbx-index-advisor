"""Read the nine Olist CSV files exactly as published and build the records loaded into both engines.

Scale S is the original data. Scale L is ten copies; copy k (0..9) gives every identifier a new value
md5(old identifier + "-" + k) while all other values, including dates, are kept.
"""
import csv
import hashlib
import os
from datetime import datetime
from decimal import Decimal

import config

FILES = dict(orders="olist_orders_dataset.csv", customers="olist_customers_dataset.csv",
             items="olist_order_items_dataset.csv", payments="olist_order_payments_dataset.csv",
             reviews="olist_order_reviews_dataset.csv", products="olist_products_dataset.csv",
             sellers="olist_sellers_dataset.csv", geolocation="olist_geolocation_dataset.csv",
             translation="product_category_name_translation.csv")


def rows(name):
    with open(os.path.join(config.DATA_DIR, FILES[name]), encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def dt(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S") if s else None


def num(s, t=int):
    return t(s) if s not in ("", None) else None


class Olist:
    """The original data held in memory once (about 100,000 orders)."""

    def __init__(self):
        self.customers = {r["customer_id"]: r for r in rows("customers")}
        self.products = {r["product_id"]: r for r in rows("products")}
        self.sellers = {r["seller_id"]: r for r in rows("sellers")}
        self.orders = [r for r in rows("orders")]
        self.items, self.payments, self.reviews = {}, {}, {}
        for r in rows("items"):
            self.items.setdefault(r["order_id"], []).append(r)
        for r in rows("payments"):
            self.payments.setdefault(r["order_id"], []).append(r)
        for r in rows("reviews"):  # keep the first review of each order (earliest creation date, then review id)
            o = self.reviews.get(r["order_id"])
            if o is None or (r["review_creation_date"], r["review_id"]) < (o["review_creation_date"], o["review_id"]):
                self.reviews[r["order_id"]] = r
        for v in self.items.values():
            v.sort(key=lambda r: int(r["order_item_id"]))
        for v in self.payments.values():
            v.sort(key=lambda r: int(r["payment_sequential"]))
        # parameter pools (drawn with their real frequencies)
        self.all_items = [r for v in self.items.values() for r in v]
        self.all_payments = [r for v in self.payments.values() for r in v]
        self.all_reviews = list(self.reviews.values())
        self.shipped = [o for o in self.orders if o["order_status"] == "shipped"]
        self.reviewed = [o for o in self.orders if o["order_id"] in self.reviews]


def make_id(old, k):
    """Identifier of record `old` in copy k of scale L (k = None means scale S: unchanged)."""
    if k is None:
        return old
    return hashlib.md5(("%s-%d" % (old, k)).encode()).hexdigest()


def copies(scale):
    return [None] if scale == "S" else list(range(config.SCALES[scale]))


def order_record(ol, o, k):
    """Canonical order with its customer, items (with product category), payments and first review."""
    I = lambda x: make_id(x, k)
    c = ol.customers[o["customer_id"]]
    items = []
    for it in ol.items.get(o["order_id"], []):
        p = ol.products.get(it["product_id"], {})
        items.append(dict(item_id=int(it["order_item_id"]), product_id=I(it["product_id"]), seller_id=I(it["seller_id"]),
                          shipping_limit_date=dt(it["shipping_limit_date"]), price=Decimal(it["price"]),
                          freight=Decimal(it["freight_value"]), category=p.get("product_category_name") or None))
    pays = [dict(seq=int(p["payment_sequential"]), type=p["payment_type"], installments=int(p["payment_installments"]),
                 value=Decimal(p["payment_value"])) for p in ol.payments.get(o["order_id"], [])]
    r = ol.reviews.get(o["order_id"])
    review = None if r is None else dict(
        id=I(r["review_id"]), score=int(r["review_score"]), title=r["review_comment_title"] or None,
        message=r["review_comment_message"] or None, creation_date=dt(r["review_creation_date"]),
        answer_ts=dt(r["review_answer_timestamp"]))
    return dict(order_id=I(o["order_id"]),
                customer=dict(id=I(c["customer_id"]), unique_id=I(c["customer_unique_id"]),
                              zip=c["customer_zip_code_prefix"], city=c["customer_city"], state=c["customer_state"]),
                status=o["order_status"], purchase_ts=dt(o["order_purchase_timestamp"]),
                approved_at=dt(o["order_approved_at"]), carrier_date=dt(o["order_delivered_carrier_date"]),
                delivered_date=dt(o["order_delivered_customer_date"]),
                estimated_date=dt(o["order_estimated_delivery_date"]), items=items, payments=pays, review=review)


def product_record(p, k):
    return dict(product_id=make_id(p["product_id"], k), category=p["product_category_name"] or None,
                name_len=num(p["product_name_lenght"]), desc_len=num(p["product_description_lenght"]),
                photos=num(p["product_photos_qty"]), weight_g=num(p["product_weight_g"]),
                length_cm=num(p["product_length_cm"]), height_cm=num(p["product_height_cm"]),
                width_cm=num(p["product_width_cm"]))


def seller_record(s, k):
    return dict(seller_id=make_id(s["seller_id"], k), zip=s["seller_zip_code_prefix"], city=s["seller_city"],
                state=s["seller_state"])
