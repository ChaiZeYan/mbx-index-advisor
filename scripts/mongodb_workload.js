// MongoDB shell (mongosh) version of scripts/mongodb_workload.py: the eight queries and three writes of the
// workload, plus one hidden-index demo, on the loaded scale-S database. Same queries as engines.py (mongo_query).
// Run in MongoDB Compass (_MONGOSH tab) or:  mongosh "<connection string>" scripts/mongodb_workload.js
// Nothing is changed permanently: each write is undone and the demo index is dropped.
(() => {
  const s = db.getSiblingDB("mbx_s");
  const ms = (t0) => (Date.now() - t0) + " ms";
  print("MongoDB version: " + s.version() + " | database: " + s.getName());

  print("\n--- data loaded (documents) ---");
  ["orders", "customers", "products", "sellers"].forEach(c => print("  " + c.padEnd(10) + s[c].countDocuments({})));

  const u = s.orders.aggregate([{ $group: { _id: "$customer.unique_id", n: { $sum: 1 } } },
                                { $sort: { n: -1, _id: 1 } }, { $limit: 1 }]).toArray()[0]._id;
  const seller = s.orders.aggregate([{ $unwind: "$items" }, { $group: { _id: "$items.seller_id", n: { $sum: 1 } } },
                                     { $sort: { n: -1, _id: 1 } }, { $limit: 1 }]).toArray()[0]._id;
  print("\nsample customer_unique_id: " + u + " | seller_id: " + seller);
  print("\n--- the eight queries ---");
  let t0;

  t0 = Date.now();
  const q1 = s.orders.find({ "customer.unique_id": u }, { status: 1, purchase_ts: 1 }).sort({ purchase_ts: -1, _id: 1 }).toArray();
  print("Q1 order history of one customer   -> " + q1.length + " orders, newest " + q1[0].purchase_ts.toISOString() + "  (" + ms(t0) + ")");

  t0 = Date.now();
  const q2 = s.orders.find({ status: "delivered", purchase_ts: { $gte: ISODate("2018-01-01"), $lt: ISODate("2018-01-31") } }, { _id: 1 }).toArray();
  print("Q2 delivered orders, 30-day window  -> " + q2.length + " orders  (" + ms(t0) + ")");

  t0 = Date.now();
  const w = { $gte: ISODate("2018-03-01"), $lt: ISODate("2018-04-30") };
  const q3 = s.orders.aggregate([
    { $match: { items: { $elemMatch: { seller_id: seller, shipping_limit_date: w } } } }, { $unwind: "$items" },
    { $match: { "items.seller_id": seller, "items.shipping_limit_date": w } },
    { $project: { i: "$items.item_id", p: "$items.product_id", d: "$items.shipping_limit_date" } }]).toArray();
  print("Q3 seller items, 60-day deadline    -> " + q3.length + " items  (" + ms(t0) + ")");

  t0 = Date.now();
  const q4 = s.orders.aggregate([
    { $match: { purchase_ts: { $gte: ISODate("2018-05-01"), $lt: ISODate("2018-06-01") } } }, { $unwind: "$items" },
    { $group: { _id: "$items.category", r: { $sum: "$items.price" } } }, { $sort: { r: -1 } }]).toArray();
  print("Q4 revenue per category, May 2018   -> " + q4.length + " categories, top: " +
        q4.slice(0, 3).map(x => x._id + " " + x.r.toString()).join(", ") + "  (" + ms(t0) + ")");

  t0 = Date.now();
  const q5 = s.orders.aggregate([{ $match: { "customer.state": "RJ", $expr: { $gt: ["$delivered_date", "$estimated_date"] } } },
                                 { $count: "n" }]).toArray();
  print("Q5 late deliveries in RJ            -> " + q5[0].n + "  (" + ms(t0) + ")");

  t0 = Date.now();
  const q6 = s.orders.find({ payments: { $elemMatch: { type: "credit_card", installments: { $gte: 10 } } } }, { _id: 1 }).toArray();
  print("Q6 credit card, 10+ instalments     -> " + q6.length + " orders  (" + ms(t0) + ")");

  t0 = Date.now();
  const q7 = s.orders.aggregate([
    { $match: { "items.category": "beleza_saude" } }, { $unwind: "$items" }, { $match: { "items.category": "beleza_saude" } },
    { $group: { _id: "$items.product_id", n: { $sum: 1 } } }, { $sort: { n: -1, _id: 1 } }, { $limit: 10 }]).toArray();
  print("Q7 top products in beleza_saude     -> best " + q7[0]._id + " (" + q7[0].n + " items)  (" + ms(t0) + ")");

  t0 = Date.now();
  const q8 = s.orders.find({ "review.score": { $lte: 2 }, "review.creation_date": { $gte: ISODate("2018-03-01"), $lt: ISODate("2018-03-31") } },
                           { "review.score": 1 }).toArray();
  print("Q8 low reviews, March 2018          -> " + q8.length + " orders  (" + ms(t0) + ")");

  print("\n--- writes (each one undone straight after) ---");
  const o = s.orders.find({ status: "shipped" }, { status: 1, delivered_date: 1 }).sort({ _id: 1 }).limit(1).toArray()[0];
  const rv = s.orders.find({ "review.score": { $lt: 5 } }, { "review.score": 1 }).sort({ _id: 1 }).limit(1).toArray()[0];
  const id = "demo0000000000000000000000000001";
  print("before : W2 order " + o._id + " status " + o.status + ", W3 order " + rv._id + " score " + rv.review.score);
  s.customers.insertOne({ _id: id, unique_id: id, state: "SP" });
  s.orders.insertOne({ _id: id, customer: { id: id, unique_id: id, city: "sao paulo", state: "SP" },
                       status: "created", purchase_ts: new Date(), items: [], payments: [] });                // W1
  s.orders.updateOne({ _id: o._id }, { $set: { status: "delivered", delivered_date: new Date() } });         // W2
  s.orders.updateOne({ _id: rv._id }, { $set: { "review.score": 5 } });                                      // W3
  const state = () => "W1 new orders " + s.orders.countDocuments({ _id: id }) + ", W2 status " +
    s.orders.findOne({ _id: o._id }).status + ", W3 score " + s.orders.findOne({ _id: rv._id }).review.score;
  print("after  : " + state());
  s.orders.deleteOne({ _id: id });
  s.customers.deleteOne({ _id: id });
  s.orders.updateOne({ _id: o._id }, { $set: { status: o.status, delivered_date: o.delivered_date } });
  s.orders.updateOne({ _id: rv._id }, { $set: { "review.score": rv.review.score } });
  print("undone : " + state());

  print("\n--- hidden index demo (MBX candidate) ---");
  const f = { status: "delivered", purchase_ts: { $gte: ISODate("2018-01-01"), $lt: ISODate("2018-01-31") } };
  const plan = () => {
    const e = s.orders.find(f, { _id: 1 }).explain("executionStats");
    const stages = [];
    let p = e.queryPlanner.winningPlan;
    while (p) { stages.push(p.stage + (p.indexName ? "(" + p.indexName + ")" : "")); p = p.inputStage || p.queryPlan; }
    const x = e.executionStats;
    return stages.join(" <- ") + "  keys examined " + x.totalKeysExamined + ", docs examined " + x.totalDocsExamined +
           ", " + x.executionTimeMillis + " ms";
  };
  s.orders.createIndex({ status: 1, purchase_ts: 1 }, { name: "demo_status_date", hidden: true });
  print("hidden : " + plan());
  s.runCommand({ collMod: "orders", index: { name: "demo_status_date", hidden: false } });
  print("visible: " + plan());
  db.getSiblingDB("admin").runCommand({ fsync: 1 });
  print("index size: " + (s.orders.stats().indexSizes.demo_status_date / 1048576).toFixed(2) + " MB");
  s.orders.dropIndex("demo_status_date");
  print("demo index dropped; indexes left on orders: " + s.orders.getIndexes().map(i => i.name).join(", "));
})();
