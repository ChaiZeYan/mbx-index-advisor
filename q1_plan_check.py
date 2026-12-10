"""Section IV-C of the paper: does an INVISIBLE MySQL index change the plan of Q1?

Times Q1 (order history of one customer) on scale S with no secondary index, with customers(customer_unique_id)
present but invisible, and with the same index visible. The index is dropped again at the end.
"""
import time

import engines

e = engines.MySQLEngine("S")
cur = e.cur
cur.execute("SELECT c.customer_unique_id FROM customers c JOIN orders o ON o.customer_id = c.customer_id ORDER BY RAND(7) LIMIT 5")
customers = [r[0] for r in cur.fetchall()]
Q1 = engines.SQL["Q1"].replace("%(u)s", "%s")


def show(label):
    cur.execute("EXPLAIN FORMAT=TREE " + Q1, (customers[0],))
    plan = cur.fetchone()[0]
    ms = []
    for u in customers:
        t0 = time.perf_counter()
        cur.execute(Q1, (u,))
        cur.fetchall()
        ms.append((time.perf_counter() - t0) * 1000)
    print("\n=== %s ===\n%s\nQ1 time for 5 customers (ms): %s" % (label, plan, ", ".join("%.1f" % x for x in ms)))


show("no secondary index")
cur.execute("CREATE INDEX mbxcheck_u ON customers (customer_unique_id) INVISIBLE")
try:
    cur.execute("ANALYZE TABLE customers")
    cur.fetchall()
    show("customers(customer_unique_id) INVISIBLE")
    cur.execute("ALTER TABLE customers ALTER INDEX mbxcheck_u VISIBLE")
    show("customers(customer_unique_id) VISIBLE")
finally:
    cur.execute("DROP INDEX mbxcheck_u ON customers")
    cur.execute("ANALYZE TABLE customers")
    cur.fetchall()
print("\nindex dropped again; leftover mbx_ indexes:", len(e.existing()))
