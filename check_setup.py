"""Check that both servers are up and the Olist data is loaded: versions, row/document counts per scale, leftover MBX indexes."""
import engines

for scale in ("S", "L"):
    my, mg = engines.MySQLEngine(scale), engines.MongoEngine(scale)
    if scale == "S":
        print("MySQL   version:", my.version())
        print("MongoDB version:", mg.version())
    print("\n=== scale %s  (MySQL database / MongoDB database: %s) ===" % (scale, my.db))
    print("MySQL tables (rows):")
    for t in engines.WORK_TABLES:
        my.cur.execute("SELECT COUNT(*) FROM %s" % t)
        print("  %-15s %10s" % (t, "{:,}".format(my.cur.fetchone()[0])))
    print("MongoDB collections (documents):")
    for c in sorted(mg.db.list_collection_names()):
        print("  %-15s %10s" % (c, "{:,}".format(mg.db[c].count_documents({}))))
    print("leftover mbx_ indexes: MySQL %d, MongoDB %d" % (len(my.existing()), len(mg.existing())))
