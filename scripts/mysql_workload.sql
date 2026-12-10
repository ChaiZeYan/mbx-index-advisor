-- MySQL: the eight queries and three writes of the workload, plus one invisible-index demo,
-- run on the loaded scale-S database. Same SQL as engines.py, with sample parameter values.
-- Run:  mysql -u root -p -t -vvv < scripts/mysql_workload.sql
-- Nothing is changed permanently: the writes are rolled back and the demo index is dropped.

USE mbx_s;
SELECT VERSION() AS mysql_version;

-- ---------------------------------------------------------------- data loaded
SELECT 'customers' AS table_name, COUNT(*) AS row_count FROM customers
UNION ALL SELECT 'orders', COUNT(*) FROM orders
UNION ALL SELECT 'order_items', COUNT(*) FROM order_items
UNION ALL SELECT 'order_payments', COUNT(*) FROM order_payments
UNION ALL SELECT 'order_reviews', COUNT(*) FROM order_reviews
UNION ALL SELECT 'products', COUNT(*) FROM products
UNION ALL SELECT 'sellers', COUNT(*) FROM sellers;

-- ---------------------------------------------------------------- sample parameters
SET @u = (SELECT c.customer_unique_id FROM customers c JOIN orders o ON o.customer_id = c.customer_id
          GROUP BY c.customer_unique_id ORDER BY COUNT(*) DESC, c.customer_unique_id LIMIT 1);
SET @seller = (SELECT seller_id FROM order_items GROUP BY seller_id ORDER BY COUNT(*) DESC, seller_id LIMIT 1);
SELECT @u AS customer_unique_id, @seller AS seller_id;

-- Q1  order history of one customer, newest first
SELECT o.order_id, o.order_status, o.order_purchase_timestamp FROM customers c JOIN orders o
  ON o.customer_id = c.customer_id WHERE c.customer_unique_id = @u
  ORDER BY o.order_purchase_timestamp DESC, o.order_id;

-- Q2  orders with a given status in a 30-day window (count shown)
SELECT COUNT(*) AS q2_orders FROM (
  SELECT order_id FROM orders WHERE order_status = 'delivered'
    AND order_purchase_timestamp >= '2018-01-01' AND order_purchase_timestamp < '2018-01-31') t;

-- Q3  a seller's items with a shipping deadline in a 60-day window (first 5 shown)
SELECT order_id, order_item_id, product_id, shipping_limit_date FROM order_items WHERE seller_id = @seller
  AND shipping_limit_date >= '2018-03-01' AND shipping_limit_date < '2018-04-30'
  ORDER BY order_id, order_item_id LIMIT 5;

-- Q4  revenue per product category for one month (top 5 shown)
SELECT p.product_category_name, SUM(i.price) AS revenue FROM orders o JOIN order_items i ON i.order_id = o.order_id
  JOIN products p ON p.product_id = i.product_id WHERE o.order_purchase_timestamp >= '2018-05-01'
  AND o.order_purchase_timestamp < '2018-06-01' GROUP BY p.product_category_name ORDER BY revenue DESC LIMIT 5;

-- Q5  late deliveries in one customer state
SELECT COUNT(*) AS q5_late_deliveries FROM customers c JOIN orders o ON o.customer_id = c.customer_id
  WHERE c.customer_state = 'RJ' AND o.order_delivered_customer_date > o.order_estimated_delivery_date;

-- Q6  orders paid by one payment type with many instalments (count shown)
SELECT COUNT(*) AS q6_orders FROM (
  SELECT DISTINCT order_id FROM order_payments WHERE payment_type = 'credit_card' AND payment_installments >= 10) t;

-- Q7  top 10 products by items sold in one category
SELECT i.product_id, COUNT(*) AS n FROM order_items i JOIN products p ON p.product_id = i.product_id
  WHERE p.product_category_name = 'beleza_saude' GROUP BY i.product_id ORDER BY n DESC, i.product_id LIMIT 10;

-- Q8  low reviews (score <= 2) created in a 30-day window (count shown)
SELECT COUNT(*) AS q8_reviews FROM (
  SELECT order_id, review_score FROM order_reviews WHERE review_score <= 2 AND review_creation_date >= '2018-03-01'
    AND review_creation_date < '2018-03-31') t;

-- ---------------------------------------------------------------- writes (rolled back)
SET @o = (SELECT order_id FROM orders WHERE order_status = 'shipped' ORDER BY order_id LIMIT 1);
SET @r = (SELECT order_id FROM order_reviews WHERE review_score < 5 ORDER BY order_id LIMIT 1);
SELECT @o AS w2_order, (SELECT order_status FROM orders WHERE order_id = @o) AS status_before,
       @r AS w3_order, (SELECT review_score FROM order_reviews WHERE order_id = @r) AS score_before;
START TRANSACTION;
-- W1  place a new order (customer, order, item, payment)
INSERT INTO customers VALUES ('demo0000000000000000000000000001', 'demo0000000000000000000000000001', '01001', 'sao paulo', 'SP');
INSERT INTO orders VALUES ('demo0000000000000000000000000001', 'demo0000000000000000000000000001', 'created',
  NOW(), NULL, NULL, NULL, NOW() + INTERVAL 10 DAY);
INSERT INTO order_items VALUES ('demo0000000000000000000000000001', 1,
  (SELECT product_id FROM products ORDER BY product_id LIMIT 1), @seller, NOW() + INTERVAL 3 DAY, 49.90, 8.50);
INSERT INTO order_payments VALUES ('demo0000000000000000000000000001', 1, 'credit_card', 2, 58.40);
-- W2  mark an order as delivered
UPDATE orders SET order_status = 'delivered', order_delivered_customer_date = NOW() WHERE order_id = @o;
-- W3  change the score of an order's review
UPDATE order_reviews SET review_score = 5 WHERE order_id = @r;
SELECT (SELECT COUNT(*) FROM orders WHERE order_id LIKE 'demo%') AS w1_new_orders,
       (SELECT order_status FROM orders WHERE order_id = @o) AS w2_status,
       (SELECT review_score FROM order_reviews WHERE order_id = @r) AS w3_score;
ROLLBACK;
SELECT (SELECT COUNT(*) FROM orders WHERE order_id LIKE 'demo%') AS after_rollback_new_orders,
       (SELECT order_status FROM orders WHERE order_id = @o) AS after_rollback_status,
       (SELECT review_score FROM order_reviews WHERE order_id = @r) AS after_rollback_score;

-- ---------------------------------------------------------------- invisible index demo (MBX candidate)
-- MBX creates each candidate INVISIBLE, makes it visible only while it is measured, and reads its size.
CREATE INDEX demo_status_date ON orders (order_status, order_purchase_timestamp) INVISIBLE;
ANALYZE TABLE orders;
EXPLAIN SELECT order_id FROM orders WHERE order_status = 'delivered'
  AND order_purchase_timestamp >= '2018-01-01' AND order_purchase_timestamp < '2018-01-31';
ALTER TABLE orders ALTER INDEX demo_status_date VISIBLE;
EXPLAIN SELECT order_id FROM orders WHERE order_status = 'delivered'
  AND order_purchase_timestamp >= '2018-01-01' AND order_purchase_timestamp < '2018-01-31';
SELECT index_name, ROUND(stat_value * @@innodb_page_size / 1048576, 2) AS size_mb
  FROM mysql.innodb_index_stats WHERE database_name = 'mbx_s' AND table_name = 'orders'
  AND index_name = 'demo_status_date' AND stat_name = 'size';
DROP INDEX demo_status_date ON orders;
ANALYZE TABLE orders;
