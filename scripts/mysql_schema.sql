-- MySQL 8.4 schema used in the experiment (same DDL as engines.py).
-- The data itself is loaded by `python runner.py load --engine mysql --scale S` (scale L = 10 copies).
-- Database names: mbx_s (scale S), mbx_l (scale L).

CREATE DATABASE IF NOT EXISTS mbx_s CHARACTER SET utf8mb4;
USE mbx_s;

CREATE TABLE customers (
  customer_id CHAR(32) PRIMARY KEY,
  customer_unique_id CHAR(32) NOT NULL,
  customer_zip_code_prefix CHAR(5),
  customer_city VARCHAR(64),
  customer_state CHAR(2)
);

CREATE TABLE orders (
  order_id CHAR(32) PRIMARY KEY,
  customer_id CHAR(32) NOT NULL,
  order_status VARCHAR(16) NOT NULL,
  order_purchase_timestamp DATETIME NOT NULL,
  order_approved_at DATETIME NULL,
  order_delivered_carrier_date DATETIME NULL,
  order_delivered_customer_date DATETIME NULL,
  order_estimated_delivery_date DATETIME NOT NULL
);

CREATE TABLE order_items (
  order_id CHAR(32) NOT NULL,
  order_item_id INT NOT NULL,
  product_id CHAR(32) NOT NULL,
  seller_id CHAR(32) NOT NULL,
  shipping_limit_date DATETIME NOT NULL,
  price DECIMAL(10,2) NOT NULL,
  freight_value DECIMAL(10,2) NOT NULL,
  PRIMARY KEY (order_id, order_item_id)
);

CREATE TABLE order_payments (
  order_id CHAR(32) NOT NULL,
  payment_sequential INT NOT NULL,
  payment_type VARCHAR(16) NOT NULL,
  payment_installments INT NOT NULL,
  payment_value DECIMAL(10,2) NOT NULL,
  PRIMARY KEY (order_id, payment_sequential)
);

CREATE TABLE order_reviews (
  order_id CHAR(32) PRIMARY KEY,
  review_id CHAR(32) NOT NULL,
  review_score TINYINT NOT NULL,
  review_comment_title VARCHAR(64) NULL,
  review_comment_message TEXT NULL,
  review_creation_date DATETIME NOT NULL,
  review_answer_timestamp DATETIME NULL
);

CREATE TABLE products (
  product_id CHAR(32) PRIMARY KEY,
  product_category_name VARCHAR(64) NULL,
  product_name_lenght INT NULL,
  product_description_lenght INT NULL,
  product_photos_qty INT NULL,
  product_weight_g INT NULL,
  product_length_cm INT NULL,
  product_height_cm INT NULL,
  product_width_cm INT NULL
);

CREATE TABLE sellers (
  seller_id CHAR(32) PRIMARY KEY,
  seller_zip_code_prefix CHAR(5),
  seller_city VARCHAR(64),
  seller_state CHAR(2)
);

CREATE TABLE geolocation (
  id INT AUTO_INCREMENT PRIMARY KEY,
  geolocation_zip_code_prefix CHAR(5),
  geolocation_lat DOUBLE,
  geolocation_lng DOUBLE,
  geolocation_city VARCHAR(64),
  geolocation_state CHAR(2)
);

CREATE TABLE product_category_name_translation (
  product_category_name VARCHAR(64) PRIMARY KEY,
  product_category_name_english VARCHAR(64)
);
