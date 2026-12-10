"""One adapter per engine: load the data, run the eleven operations, and create, hide, show, drop and size indexes.

Both adapters return read results in the same canonical form, so results can be compared across index
configurations and across engines.
"""
import hashlib
import json
import time
from decimal import Decimal

import config
import olist

INDEX_PREFIX = "mbx_"


def digest(result):
    return hashlib.md5(repr(result).encode()).hexdigest()[:16]


def iso(d):
    return d.isoformat() if d is not None else None


def money(x):
    return "%.2f" % Decimal(str(x))


class Candidate(tuple):
    """(table or collection, columns). Name is stable across runs."""

    def __new__(cls, table, cols):
        return super().__new__(cls, (table, tuple(cols)))

    @property
    def table(self):
        return self[0]

    @property
    def cols(self):
        return self[1]

    @property
    def name(self):
        return INDEX_PREFIX + hashlib.md5(repr(tuple(self)).encode()).hexdigest()[:10]

    def label(self):
        return "%s(%s)" % (self.table, ", ".join(self.cols))


# ====================================================================== MySQL
DDL = [
    """CREATE TABLE customers (customer_id CHAR(32) PRIMARY KEY, customer_unique_id CHAR(32) NOT NULL,
       customer_zip_code_prefix CHAR(5), customer_city VARCHAR(64), customer_state CHAR(2))""",
    """CREATE TABLE orders (order_id CHAR(32) PRIMARY KEY, customer_id CHAR(32) NOT NULL, order_status VARCHAR(16) NOT NULL,
       order_purchase_timestamp DATETIME NOT NULL, order_approved_at DATETIME NULL, order_delivered_carrier_date DATETIME NULL,
       order_delivered_customer_date DATETIME NULL, order_estimated_delivery_date DATETIME NOT NULL)""",
    """CREATE TABLE order_items (order_id CHAR(32) NOT NULL, order_item_id INT NOT NULL, product_id CHAR(32) NOT NULL,
       seller_id CHAR(32) NOT NULL, shipping_limit_date DATETIME NOT NULL, price DECIMAL(10,2) NOT NULL,
       freight_value DECIMAL(10,2) NOT NULL, PRIMARY KEY (order_id, order_item_id))""",
    """CREATE TABLE order_payments (order_id CHAR(32) NOT NULL, payment_sequential INT NOT NULL, payment_type VARCHAR(16) NOT NULL,
       payment_installments INT NOT NULL, payment_value DECIMAL(10,2) NOT NULL, PRIMARY KEY (order_id, payment_sequential))""",
    """CREATE TABLE order_reviews (order_id CHAR(32) PRIMARY KEY, review_id CHAR(32) NOT NULL, review_score TINYINT NOT NULL,
       review_comment_title VARCHAR(64) NULL, review_comment_message TEXT NULL, review_creation_date DATETIME NOT NULL,
       review_answer_timestamp DATETIME NULL)""",
    """CREATE TABLE products (product_id CHAR(32) PRIMARY KEY, product_category_name VARCHAR(64) NULL,
       product_name_lenght INT NULL, product_description_lenght INT NULL, product_photos_qty INT NULL,
       product_weight_g INT NULL, product_length_cm INT NULL, product_height_cm INT NULL, product_width_cm INT NULL)""",
    """CREATE TABLE sellers (seller_id CHAR(32) PRIMARY KEY, seller_zip_code_prefix CHAR(5), seller_city VARCHAR(64),
       seller_state CHAR(2))""",
    """CREATE TABLE geolocation (id INT AUTO_INCREMENT PRIMARY KEY, geolocation_zip_code_prefix CHAR(5),
       geolocation_lat DOUBLE, geolocation_lng DOUBLE, geolocation_city VARCHAR(64), geolocation_state CHAR(2))""",
    """CREATE TABLE product_category_name_translation (product_category_name VARCHAR(64) PRIMARY KEY,
       product_category_name_english VARCHAR(64))""",
]
WORK_TABLES = ["customers", "orders", "order_items", "order_payments", "order_reviews", "products", "sellers"]

SQL = {
    "Q1": ("SELECT o.order_id, o.order_status, o.order_purchase_timestamp FROM customers c JOIN orders o "
           "ON o.customer_id = c.customer_id WHERE c.customer_unique_id = %(u)s "
           "ORDER BY o.order_purchase_timestamp DESC, o.order_id"),
    "Q2": ("SELECT order_id FROM orders WHERE order_status = %(s)s AND order_purchase_timestamp >= %(d1)s "
           "AND order_purchase_timestamp < %(d2)s"),
    "Q3": ("SELECT order_id, order_item_id, product_id, shipping_limit_date FROM order_items WHERE seller_id = %(s)s "
           "AND shipping_limit_date >= %(d1)s AND shipping_limit_date < %(d2)s"),
    "Q4": ("SELECT p.product_category_name, SUM(i.price) FROM orders o JOIN order_items i ON i.order_id = o.order_id "
           "JOIN products p ON p.product_id = i.product_id WHERE o.order_purchase_timestamp >= %(d1)s "
           "AND o.order_purchase_timestamp < %(d2)s GROUP BY p.product_category_name"),
    "Q5": ("SELECT COUNT(*) FROM customers c JOIN orders o ON o.customer_id = c.customer_id WHERE c.customer_state = %(st)s "
           "AND o.order_delivered_customer_date > o.order_estimated_delivery_date"),
    "Q6": "SELECT DISTINCT order_id FROM order_payments WHERE payment_type = %(t)s AND payment_installments >= %(n)s",
    "Q7": ("SELECT i.product_id, COUNT(*) AS n FROM order_items i JOIN products p ON p.product_id = i.product_id "
           "WHERE p.product_category_name = %(c)s GROUP BY i.product_id ORDER BY n DESC, i.product_id LIMIT 10"),
    "Q8": ("SELECT order_id, review_score FROM order_reviews WHERE review_score <= 2 AND review_creation_date >= %(d1)s "
           "AND review_creation_date < %(d2)s"),
}


def canon_mysql(op, rows):
    if op == "Q1":
        return [(a, b, iso(c)) for a, b, c in rows]
    if op in ("Q2", "Q6"):
        return sorted(r[0] for r in rows)
    if op == "Q3":
        return sorted((a, int(b), c, iso(d)) for a, b, c, d in rows)
    if op == "Q4":
        return sorted((a or "", money(b)) for a, b in rows)
    if op == "Q5":
        return int(rows[0][0])
    if op == "Q7":
        return [(a, int(b)) for a, b in rows]
    if op == "Q8":
        return sorted((a, int(b)) for a, b in rows)


class MySQLEngine:
    name = "mysql"

    def __init__(self, scale):
        import pymysql
        self.scale, self.db = scale, config.DB_NAME[scale]
        self.conn = pymysql.connect(**config.MYSQL, autocommit=True, charset="utf8mb4", connect_timeout=30,
                                    read_timeout=3600, write_timeout=3600)
        self.cur = self.conn.cursor()
        self.cur.execute("CREATE DATABASE IF NOT EXISTS %s CHARACTER SET utf8mb4" % self.db)
        self.cur.execute("USE %s" % self.db)
        self.cur.execute("SET SESSION information_schema_stats_expiry = 0")

    def version(self):
        self.cur.execute("SELECT VERSION()")
        return self.cur.fetchone()[0]

    # ---------------------------------------------------------------- loading
    def loaded(self):
        self.cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=%s AND table_name='orders'", (self.db,))
        if not self.cur.fetchone()[0]:
            return False
        self.cur.execute("SELECT COUNT(*) FROM orders")
        return self.cur.fetchone()[0] > 0

    def load(self, ol):
        c = self.cur
        c.execute("DROP DATABASE IF EXISTS %s" % self.db)
        c.execute("CREATE DATABASE %s CHARACTER SET utf8mb4" % self.db)
        c.execute("USE %s" % self.db)
        for d in DDL:
            c.execute(d)
        c.execute("SET SESSION unique_checks = 0")
        self.conn.autocommit(False)
        buf = {t: [] for t in WORK_TABLES}
        ins = {
            "customers": "INSERT INTO customers VALUES (%s,%s,%s,%s,%s)",
            "orders": "INSERT INTO orders VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            "order_items": "INSERT INTO order_items VALUES (%s,%s,%s,%s,%s,%s,%s)",
            "order_payments": "INSERT INTO order_payments VALUES (%s,%s,%s,%s,%s)",
            "order_reviews": "INSERT INTO order_reviews VALUES (%s,%s,%s,%s,%s,%s,%s)",
            "products": "INSERT INTO products VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            "sellers": "INSERT INTO sellers VALUES (%s,%s,%s,%s)",
        }

        def flush(force=False):
            for t, rows in buf.items():
                if rows and (force or len(rows) >= 2000):
                    c.executemany(ins[t], rows)
                    rows.clear()
            self.conn.commit()

        for k in olist.copies(self.scale):
            for p in ol.products.values():
                r = olist.product_record(p, k)
                buf["products"].append(tuple(r.values()))
            for s in ol.sellers.values():
                buf["sellers"].append(tuple(olist.seller_record(s, k).values()))
            for o in ol.orders:
                for t, row in self.rows_of(olist.order_record(ol, o, k)):
                    buf[t].extend(row)
                if len(buf["orders"]) >= 2000:
                    flush()
            flush(True)
        geo = [(r["geolocation_zip_code_prefix"], float(r["geolocation_lat"]), float(r["geolocation_lng"]),
                r["geolocation_city"], r["geolocation_state"]) for r in olist.rows("geolocation")]
        for i in range(0, len(geo), 5000):
            c.executemany("INSERT INTO geolocation (geolocation_zip_code_prefix, geolocation_lat, geolocation_lng, "
                          "geolocation_city, geolocation_state) VALUES (%s,%s,%s,%s,%s)", geo[i:i + 5000])
        c.executemany("INSERT INTO product_category_name_translation VALUES (%s,%s)",
                      [(r["product_category_name"], r["product_category_name_english"]) for r in olist.rows("translation")])
        self.conn.commit()
        self.conn.autocommit(True)
        c.execute("SET SESSION unique_checks = 1")
        self.analyze()

    @staticmethod
    def rows_of(rec):
        cu = rec["customer"]
        out = [("customers", [(cu["id"], cu["unique_id"], cu["zip"], cu["city"], cu["state"])]),
               ("orders", [(rec["order_id"], cu["id"], rec["status"], rec["purchase_ts"], rec["approved_at"],
                            rec["carrier_date"], rec["delivered_date"], rec["estimated_date"])]),
               ("order_items", [(rec["order_id"], i["item_id"], i["product_id"], i["seller_id"], i["shipping_limit_date"],
                                 i["price"], i["freight"]) for i in rec["items"]]),
               ("order_payments", [(rec["order_id"], p["seq"], p["type"], p["installments"], p["value"]) for p in rec["payments"]])]
        r = rec["review"]
        if r:
            out.append(("order_reviews", [(rec["order_id"], r["id"], r["score"], r["title"], r["message"],
                                           r["creation_date"], r["answer_ts"])]))
        return out

    def analyze(self):
        self.cur.execute("ANALYZE TABLE " + ", ".join(WORK_TABLES))
        self.cur.fetchall()

    def counts(self):
        out = {}
        for t in WORK_TABLES + ["geolocation", "product_category_name_translation"]:
            self.cur.execute("SELECT COUNT(*) FROM " + t)
            out[t] = self.cur.fetchone()[0]
        return out

    def data_size(self):
        """D: on-disk size of the tables used by the workload (clustered index = data in InnoDB)."""
        self.analyze()
        self.cur.execute("SELECT SUM(data_length) FROM information_schema.tables WHERE table_schema=%s AND table_name IN ("
                         + ",".join(["%s"] * len(WORK_TABLES)) + ")", [self.db] + WORK_TABLES)
        return int(self.cur.fetchone()[0])

    # ---------------------------------------------------------------- operations
    def read(self, op, p):
        self.cur.execute(SQL[op], p)
        return canon_mysql(op, self.cur.fetchall())

    def before_write(self, op, p):
        """Untimed: remember what is needed to undo the write."""
        if op == "W2":
            self.cur.execute("SELECT order_status, order_delivered_customer_date FROM orders WHERE order_id=%s", (p["o"],))
            return ("W2", p["o"], self.cur.fetchone())
        if op == "W3":
            self.cur.execute("SELECT review_score FROM order_reviews WHERE order_id=%s", (p["o"],))
            return ("W3", p["o"], self.cur.fetchone()[0])
        return ("W1", p["rec"]["order_id"], p["rec"]["customer"]["id"])

    def write(self, op, p):
        c = self.cur
        if op == "W1":
            c.execute("BEGIN")
            for t, rows in self.rows_of(p["rec"]):
                if rows:
                    c.executemany("INSERT INTO %s VALUES (%s)" % (t, ",".join(["%s"] * len(rows[0]))), rows)
            c.execute("COMMIT")
        elif op == "W2":
            c.execute("UPDATE orders SET order_status='delivered', order_delivered_customer_date=%s WHERE order_id=%s",
                      (p["d"], p["o"]))
        elif op == "W3":
            c.execute("UPDATE order_reviews SET review_score=%s WHERE order_id=%s", (p["score"], p["o"]))

    def undo(self, log):
        c = self.cur
        for kind, oid, old in reversed(log):
            if kind == "W1":
                for t in ("order_payments", "order_items", "order_reviews", "orders"):
                    c.execute("DELETE FROM %s WHERE order_id=%%s" % t, (oid,))
                c.execute("DELETE FROM customers WHERE customer_id=%s", (old,))
            elif kind == "W2":
                c.execute("UPDATE orders SET order_status=%s, order_delivered_customer_date=%s WHERE order_id=%s",
                          (old[0], old[1], oid))
            elif kind == "W3":
                c.execute("UPDATE order_reviews SET review_score=%s WHERE order_id=%s", (old, oid))

    def explain_cost(self, op, p):
        self.cur.execute("EXPLAIN FORMAT=JSON " + SQL[op], p)
        return float(json.loads(self.cur.fetchone()[0])["query_block"]["cost_info"]["query_cost"])

    def clear_plan_cache(self):
        pass

    # ---------------------------------------------------------------- indexes
    def create_index(self, cand, hidden):
        self.cur.execute("CREATE INDEX %s ON %s (%s)%s" % (cand.name, cand.table, ", ".join(cand.cols),
                                                         " INVISIBLE" if hidden else ""))

    def set_visible(self, cand, visible):
        self.cur.execute("ALTER TABLE %s ALTER INDEX %s %s" % (cand.table, cand.name, "VISIBLE" if visible else "INVISIBLE"))

    def drop_index(self, cand):
        self.cur.execute("DROP INDEX %s ON %s" % (cand.name, cand.table))

    def existing(self):
        self.cur.execute("SELECT DISTINCT table_name, index_name FROM information_schema.statistics "
                         "WHERE table_schema=%s AND index_name LIKE 'mbx\\_%%'", (self.db,))
        return self.cur.fetchall()

    def drop_all(self):
        for t, n in self.existing():
            self.cur.execute("DROP INDEX %s ON %s" % (n, t))

    def index_sizes(self, cands):
        """Bytes per index: pages from mysql.innodb_index_stats after ANALYZE TABLE, times the page size."""
        tabs = sorted({c.table for c in cands})
        if tabs:
            self.cur.execute("ANALYZE TABLE " + ", ".join(tabs))
            self.cur.fetchall()
        self.cur.execute("SELECT @@innodb_page_size")
        page = self.cur.fetchone()[0]
        out = {}
        for c in cands:
            self.cur.execute("SELECT stat_value FROM mysql.innodb_index_stats WHERE database_name=%s AND table_name=%s "
                             "AND index_name=%s AND stat_name='size'", (self.db, c.table, c.name))
            out[c] = int(self.cur.fetchone()[0]) * page
        return out

    def close(self):
        self.conn.close()


# ====================================================================== MongoDB
def mongo_query(op, p):
    """Return ('find', coll, filter, projection, sort) or ('aggregate', coll, pipeline)."""
    if op == "Q1":
        return ("find", "orders", {"customer.unique_id": p["u"]}, {"status": 1, "purchase_ts": 1},
                [("purchase_ts", -1), ("_id", 1)])
    if op == "Q2":
        return ("find", "orders", {"status": p["s"], "purchase_ts": {"$gte": p["d1"], "$lt": p["d2"]}}, {"_id": 1}, None)
    if op == "Q3":
        m = {"seller_id": p["s"], "shipping_limit_date": {"$gte": p["d1"], "$lt": p["d2"]}}
        return ("aggregate", "orders", [
            {"$match": {"items": {"$elemMatch": m}}}, {"$unwind": "$items"},
            {"$match": {"items.seller_id": p["s"], "items.shipping_limit_date": {"$gte": p["d1"], "$lt": p["d2"]}}},
            {"$project": {"i": "$items.item_id", "p": "$items.product_id", "d": "$items.shipping_limit_date"}}])
    if op == "Q4":
        return ("aggregate", "orders", [
            {"$match": {"purchase_ts": {"$gte": p["d1"], "$lt": p["d2"]}}}, {"$unwind": "$items"},
            {"$group": {"_id": "$items.category", "r": {"$sum": "$items.price"}}}])
    if op == "Q5":
        return ("aggregate", "orders", [
            {"$match": {"customer.state": p["st"], "$expr": {"$gt": ["$delivered_date", "$estimated_date"]}}},
            {"$count": "n"}])
    if op == "Q6":
        return ("find", "orders", {"payments": {"$elemMatch": {"type": p["t"], "installments": {"$gte": p["n"]}}}},
                {"_id": 1}, None)
    if op == "Q7":
        return ("aggregate", "orders", [
            {"$match": {"items.category": p["c"]}}, {"$unwind": "$items"}, {"$match": {"items.category": p["c"]}},
            {"$group": {"_id": "$items.product_id", "n": {"$sum": 1}}}, {"$sort": {"n": -1, "_id": 1}}, {"$limit": 10}])
    if op == "Q8":
        return ("find", "orders", {"review.score": {"$lte": 2}, "review.creation_date": {"$gte": p["d1"], "$lt": p["d2"]}},
                {"review.score": 1}, None)
    raise ValueError(op)


def canon_mongo(op, docs):
    if op == "Q1":
        return [(d["_id"], d["status"], iso(d["purchase_ts"])) for d in docs]
    if op in ("Q2", "Q6"):
        return sorted(d["_id"] for d in docs)
    if op == "Q3":
        return sorted((d["_id"], int(d["i"]), d["p"], iso(d["d"])) for d in docs)
    if op == "Q4":
        return sorted((d["_id"] or "", money(d["r"].to_decimal())) for d in docs)
    if op == "Q5":
        return int(docs[0]["n"]) if docs else 0
    if op == "Q7":
        return [(d["_id"], int(d["n"])) for d in docs]
    if op == "Q8":
        return sorted((d["_id"], int(d["review"]["score"])) for d in docs)


def to_doc(rec):
    from bson.decimal128 import Decimal128
    d = dict(_id=rec["order_id"],
             customer=dict(id=rec["customer"]["id"], unique_id=rec["customer"]["unique_id"],
                           city=rec["customer"]["city"], state=rec["customer"]["state"]),
             status=rec["status"], purchase_ts=rec["purchase_ts"], approved_at=rec["approved_at"],
             carrier_date=rec["carrier_date"], delivered_date=rec["delivered_date"], estimated_date=rec["estimated_date"],
             items=[dict(i, price=Decimal128(i["price"]), freight=Decimal128(i["freight"])) for i in rec["items"]],
             payments=[dict(p, value=Decimal128(p["value"])) for p in rec["payments"]])
    if rec["review"]:
        d["review"] = rec["review"]
    return d


def customer_doc(rec):
    c = rec["customer"]
    return dict(_id=c["id"], unique_id=c["unique_id"], zip=c["zip"], city=c["city"], state=c["state"])


MONGO_COLLS = ["orders", "customers", "products", "sellers"]


class MongoEngine:
    name = "mongodb"

    def __init__(self, scale):
        from pymongo import MongoClient
        self.scale = scale
        self.client = MongoClient(config.MONGO_URI, socketTimeoutMS=3600_000)
        self.db = self.client[config.DB_NAME[scale]]

    def version(self):
        return self.client.server_info()["version"]

    def loaded(self):
        return self.db["orders"].estimated_document_count() > 0

    def load(self, ol):
        from bson.decimal128 import Decimal128  # noqa: F401
        self.client.drop_database(self.db.name)
        o, cu, pr, se = (self.db[c] for c in MONGO_COLLS)
        for k in olist.copies(self.scale):
            pr.insert_many([dict(_id=r.pop("product_id"), **r) for r in (olist.product_record(p, k) for p in ol.products.values())],
                           ordered=False)
            se.insert_many([dict(_id=r.pop("seller_id"), **r) for r in (olist.seller_record(s, k) for s in ol.sellers.values())],
                           ordered=False)
            bo, bc = [], []
            for x in ol.orders:
                rec = olist.order_record(ol, x, k)
                bo.append(to_doc(rec))
                bc.append(customer_doc(rec))
                if len(bo) >= 2000:
                    o.insert_many(bo, ordered=False); cu.insert_many(bc, ordered=False); bo, bc = [], []
            if bo:
                o.insert_many(bo, ordered=False); cu.insert_many(bc, ordered=False)
        self.flush()

    def flush(self):
        self.client.admin.command("fsync")

    def counts(self):
        return {c: self.db[c].count_documents({}) for c in MONGO_COLLS}

    def coll_stats(self, c):
        return next(self.db[c].aggregate([{"$collStats": {"storageStats": {}}}]))["storageStats"]

    def data_size(self):
        """D: on-disk (compressed) size of the four collections."""
        self.flush()
        return int(sum(self.coll_stats(c)["storageSize"] for c in MONGO_COLLS))

    # ---------------------------------------------------------------- operations
    def _run(self, q):
        if q[0] == "find":
            _, c, f, proj, sort = q
            cur = self.db[c].find(f, proj)
            if sort:
                cur = cur.sort(sort)
            return list(cur)
        return list(self.db[q[1]].aggregate(q[2]))

    def read(self, op, p):
        return canon_mongo(op, self._run(mongo_query(op, p)))

    def before_write(self, op, p):
        if op == "W2":
            d = self.db.orders.find_one({"_id": p["o"]}, {"status": 1, "delivered_date": 1})
            return ("W2", p["o"], (d["status"], d.get("delivered_date")))
        if op == "W3":
            d = self.db.orders.find_one({"_id": p["o"]}, {"review.score": 1})
            return ("W3", p["o"], d["review"]["score"])
        return ("W1", p["rec"]["order_id"], p["rec"]["customer"]["id"])

    def write(self, op, p):
        if op == "W1":
            self.db.customers.insert_one(customer_doc(p["rec"]))
            self.db.orders.insert_one(to_doc(p["rec"]))
        elif op == "W2":
            self.db.orders.update_one({"_id": p["o"]}, {"$set": {"status": "delivered", "delivered_date": p["d"]}})
        elif op == "W3":
            self.db.orders.update_one({"_id": p["o"]}, {"$set": {"review.score": p["score"]}})

    def undo(self, log):
        for kind, oid, old in reversed(log):
            if kind == "W1":
                self.db.orders.delete_one({"_id": oid})
                self.db.customers.delete_one({"_id": old})
            elif kind == "W2":
                self.db.orders.update_one({"_id": oid}, {"$set": {"status": old[0], "delivered_date": old[1]}})
            elif kind == "W3":
                self.db.orders.update_one({"_id": oid}, {"$set": {"review.score": old}})

    def explain_cost(self, op, p):
        """Keys plus documents examined, from explain in executionStats mode."""
        q = mongo_query(op, p)
        if q[0] == "find":
            cmd = {"find": q[1], "filter": q[2], "projection": q[3]}
            if q[4]:
                cmd["sort"] = dict(q[4])
        else:
            cmd = {"aggregate": q[1], "pipeline": q[2], "cursor": {}}
        e = self.db.command({"explain": cmd, "verbosity": "executionStats"})
        found = []

        def walk(x):
            if isinstance(x, dict):
                if "totalKeysExamined" in x and "totalDocsExamined" in x:
                    found.append(x["totalKeysExamined"] + x["totalDocsExamined"])
                    return
                for v in x.values():
                    walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(e)
        return float(sum(found))

    def clear_plan_cache(self):
        self.db.command("planCacheClear", "orders")

    # ---------------------------------------------------------------- indexes
    def create_index(self, cand, hidden):
        self.db[cand.table].create_index([(c, 1) for c in cand.cols], name=cand.name, hidden=hidden)

    def set_visible(self, cand, visible):
        self.db.command("collMod", cand.table, index={"name": cand.name, "hidden": not visible})

    def drop_index(self, cand):
        self.db[cand.table].drop_index(cand.name)

    def existing(self):
        return [(c, i["name"]) for c in MONGO_COLLS for i in self.db[c].list_indexes() if i["name"].startswith(INDEX_PREFIX)]

    def drop_all(self):
        for c, n in self.existing():
            self.db[c].drop_index(n)

    def index_sizes(self, cands):
        self.flush()
        st = {t: self.coll_stats(t)["indexSizes"] for t in {c.table for c in cands}}
        return {c: int(st[c.table][c.name]) for c in cands}

    def close(self):
        self.client.close()


def engine(name, scale):
    return {"mysql": MySQLEngine, "mongodb": MongoEngine}[name](scale)


def timed(fn, *a):
    t = time.perf_counter()
    r = fn(*a)
    return (time.perf_counter() - t) * 1000.0, r
