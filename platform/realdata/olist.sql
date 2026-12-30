CREATE SCHEMA IF NOT EXISTS olist;
CREATE TABLE IF NOT EXISTS olist.import_manifest (
    key text PRIMARY KEY CHECK (key = 'dataset'),
    version integer NOT NULL,
    archive_sha256 text NOT NULL,
    imported_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS olist.customers (
    id text PRIMARY KEY, grouping_id text NOT NULL, state text NOT NULL
);
CREATE TABLE IF NOT EXISTS olist.sellers (id text PRIMARY KEY, state text NOT NULL);
CREATE TABLE IF NOT EXISTS olist.products (
    id text PRIMARY KEY, category_pt text, category_en text, weight_g numeric,
    length_cm numeric, height_cm numeric, width_cm numeric
);
CREATE TABLE IF NOT EXISTS olist.orders (
    id text PRIMARY KEY, customer_id text NOT NULL REFERENCES olist.customers(id),
    status text NOT NULL, purchased_at timestamp NOT NULL, approved_at timestamp,
    sent_to_carrier_at timestamp, delivered_at timestamp, estimated_delivery_at timestamp
);
CREATE TABLE IF NOT EXISTS olist.items (
    order_id text NOT NULL REFERENCES olist.orders(id), line integer NOT NULL,
    product_id text NOT NULL REFERENCES olist.products(id),
    seller_id text NOT NULL REFERENCES olist.sellers(id), ship_by timestamp NOT NULL,
    amount numeric(12,2) NOT NULL CHECK (amount >= 0),
    freight numeric(12,2) NOT NULL CHECK (freight >= 0), PRIMARY KEY (order_id, line)
);
CREATE TABLE IF NOT EXISTS olist.payments (
    order_id text NOT NULL REFERENCES olist.orders(id), sequence integer NOT NULL,
    method text NOT NULL, installments integer NOT NULL CHECK (installments >= 0),
    amount numeric(12,2) NOT NULL CHECK (amount >= 0), PRIMARY KEY (order_id, sequence)
);
CREATE TABLE IF NOT EXISTS olist.reviews (
    ordinal integer PRIMARY KEY, order_id text NOT NULL REFERENCES olist.orders(id),
    score integer NOT NULL CHECK (score BETWEEN 1 AND 5), created_at timestamp NOT NULL,
    answered_at timestamp NOT NULL
);
CREATE INDEX IF NOT EXISTS customers_group ON olist.customers(grouping_id);
CREATE INDEX IF NOT EXISTS orders_customer ON olist.orders(customer_id);
CREATE INDEX IF NOT EXISTS orders_status_date ON olist.orders(status, purchased_at);
CREATE INDEX IF NOT EXISTS items_product ON olist.items(product_id);
CREATE INDEX IF NOT EXISTS items_seller ON olist.items(seller_id);
CREATE INDEX IF NOT EXISTS reviews_order ON olist.reviews(order_id);
