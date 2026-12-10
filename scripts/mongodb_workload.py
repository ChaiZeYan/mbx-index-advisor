"""MongoDB: the eight queries and three writes of the workload, plus one hidden-index demo, on the loaded scale-S
database. Same queries as engines.py (mongo_query), with sample parameter values.
Run:  python scripts/mongodb_workload.py      (uses MBX_MONGO_URI)
Nothing is changed permanently: each write is undone and the demo index is dropped.
"""
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import config  # noqa: E402
import engines  # noqa: E402
from pymongo import MongoClient  # noqa: E402

cli = MongoClient(config.MONGO_URI)
db = cli[config.DB_NAME["S"]]
print("MongoDB version:", cli.server_info()["version"], "| database:", db.name)

print("\n--- data loaded (documents) ---")
for c in engines.MONGO_COLLS:
    print("  %-10s %8s" % (c, "{:,}".format(db[c].count_documents({}))))

u = next(db.orders.aggregate([{"$group": {"_id": "$customer.unique_id", "n": {"$sum": 1}}},
                              {"$sort": {"n": -1, "_id": 1}}, {"$limit": 1}]))["_id"]
seller = next(db.orders.aggregate([{"$unwind": "$items"}, {"$group": {"_id": "$items.seller_id", "n": {"$sum": 1}}},
                                   {"$sort": {"n": -1, "_id": 1}}, {"$limit": 1}]))["_id"]
print("\nsample customer_unique_id:", u, "| seller_id:", seller)

P = {
    "Q1": {"u": u},
    "Q2": {"s": "delivered", "d1": datetime(2018, 1, 1), "d2": datetime(2018, 1, 31)},
    "Q3": {"s": seller, "d1": datetime(2018, 3, 1), "d2": datetime(2018, 4, 30)},
    "Q4": {"d1": datetime(2018, 5, 1), "d2": datetime(2018, 6, 1)},
    "Q5": {"st": "RJ"},
    "Q6": {"t": "credit_card", "n": 10},
    "Q7": {"c": "beleza_saude"},
    "Q8": {"d1": datetime(2018, 3, 1), "d2": datetime(2018, 3, 31)},
}


def show(q):
    """Print the query the way it would be typed in mongosh."""
    if q[0] == "find":
        s = "db.%s.find(%s, %s)" % (q[1], q[2], q[3])
        return s + (".sort(%s)" % dict(q[4]) if q[4] else "")
    return "db.%s.aggregate(%s)" % (q[1], q[2])


print("\n--- the eight queries (same results as the MySQL script) ---")
for op, p in P.items():
    q = engines.mongo_query(op, p)
    t0 = time.perf_counter()
    r = engines.canon_mongo(op, engines.MongoEngine._run(type("E", (), {"db": db})(), q))
    ms = (time.perf_counter() - t0) * 1000
    print("\n%s  %s" % (op, show(q)))
    if op in ("Q2", "Q6", "Q8"):
        print("    -> %d documents  (%.1f ms)" % (len(r), ms))
    elif op == "Q5":
        print("    -> count = %d  (%.1f ms)" % (r, ms))
    elif op == "Q4":
        top = sorted(r, key=lambda x: -float(x[1]))[:5]
        print("    -> %d categories, top 5: %s  (%.1f ms)" % (len(r), top, ms))
    else:
        print("    -> %d rows, first 5: %s  (%.1f ms)" % (len(r), r[:5], ms))

print("\n--- writes (each one undone straight after) ---")
o = db.orders.find_one({"status": "shipped"}, {"status": 1, "delivered_date": 1}, sort=[("_id", 1)])
rv = db.orders.find_one({"review.score": {"$lt": 5}}, {"review.score": 1}, sort=[("_id", 1)])
print("before writes: W2 order %s status %s, W3 order %s score %s" % (o["_id"], o["status"], rv["_id"], rv["review"]["score"]))
new = {"_id": "demo0000000000000000000000000001", "customer": {"id": "demo0000000000000000000000000001",
       "unique_id": "demo0000000000000000000000000001", "city": "sao paulo", "state": "SP"},
       "status": "created", "purchase_ts": datetime.now(), "items": [], "payments": []}
db.customers.insert_one({"_id": new["customer"]["id"], "unique_id": new["customer"]["unique_id"], "state": "SP"})
db.orders.insert_one(new)                                                                             # W1
db.orders.update_one({"_id": o["_id"]}, {"$set": {"status": "delivered", "delivered_date": datetime.now()}})  # W2
db.orders.update_one({"_id": rv["_id"]}, {"$set": {"review.score": 5}})                                # W3
print("after writes : W1 new orders %d, W2 status %s, W3 score %s" % (
    db.orders.count_documents({"_id": {"$regex": "^demo"}}), db.orders.find_one({"_id": o["_id"]})["status"],
    db.orders.find_one({"_id": rv["_id"]})["review"]["score"]))
db.orders.delete_one({"_id": new["_id"]})
db.customers.delete_one({"_id": new["customer"]["id"]})
db.orders.update_one({"_id": o["_id"]}, {"$set": {"status": o["status"], "delivered_date": o.get("delivered_date")}})
db.orders.update_one({"_id": rv["_id"]}, {"$set": {"review.score": rv["review"]["score"]}})
print("after undo   : W1 new orders %d, W2 status %s, W3 score %s" % (
    db.orders.count_documents({"_id": {"$regex": "^demo"}}), db.orders.find_one({"_id": o["_id"]})["status"],
    db.orders.find_one({"_id": rv["_id"]})["review"]["score"]))

print("\n--- hidden index demo (MBX candidate) ---")
q2 = {"status": "delivered", "purchase_ts": {"$gte": datetime(2018, 1, 1), "$lt": datetime(2018, 1, 31)}}


def plan():
    e = db.command({"explain": {"find": "orders", "filter": q2, "projection": {"_id": 1}}, "verbosity": "executionStats"})
    s, stages = e["queryPlanner"]["winningPlan"], []
    while s:
        stages.append(s["stage"] + ("(%s)" % s["indexName"] if "indexName" in s else ""))
        s = s.get("inputStage") or s.get("queryPlan")
    x = e["executionStats"]
    return "%s  keys examined %d, docs examined %d, %d ms" % (" <- ".join(stages), x["totalKeysExamined"],
                                                              x["totalDocsExamined"], x["executionTimeMillis"])


db.orders.create_index([("status", 1), ("purchase_ts", 1)], name="demo_status_date", hidden=True)
print("hidden : ", plan())
db.command("collMod", "orders", index={"name": "demo_status_date", "hidden": False})
print("visible: ", plan())
cli.admin.command("fsync")
size = db.command("collStats", "orders")["indexSizes"]["demo_status_date"]
print("index size: %.2f MB" % (size / 1048576))
db.orders.drop_index("demo_status_date")
print("demo index dropped; indexes left on orders:", [i["name"] for i in db.orders.list_indexes()])
