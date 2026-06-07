-- E-Commerce Schema
-- Seed data included for local SQLite testing

CREATE TABLE customers (
  id INT PRIMARY KEY,
  name VARCHAR(100) NOT NULL,
  email VARCHAR(100) UNIQUE,
  country VARCHAR(50),
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE orders (
  id INT PRIMARY KEY,
  customer_id INT,
  total FLOAT CHECK (total >= 0),
  status VARCHAR(20) DEFAULT 'pending',
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (customer_id) REFERENCES customers(id)
);

CREATE TABLE products (
  id INT PRIMARY KEY,
  name VARCHAR(100) NOT NULL,
  price FLOAT CHECK (price >= 0),
  category VARCHAR(50),
  stock INT DEFAULT 0
);

CREATE TABLE order_items (
  id INT PRIMARY KEY,
  order_id INT,
  product_id INT,
  qty INT CHECK (qty > 0),
  unit_price FLOAT,
  FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
  FOREIGN KEY (product_id) REFERENCES products(id)
);

-- Seed Data
INSERT INTO customers (id, name, email, country) VALUES
(1, 'Alice Green', 'alice@example.com', 'USA'),
(2, 'Bob Smith', 'bob@example.com', 'Canada'),
(3, 'Charlie Brown', 'charlie@example.com', 'UK'),
(4, 'Diana Prince', 'diana@example.com', 'Germany'),
(5, 'Evan Wright', 'evan@example.com', 'Japan');

INSERT INTO products (id, name, price, category, stock) VALUES
(1, 'Wireless Mouse', 29.99, 'Electronics', 150),
(2, 'Denim Jacket', 89.99, 'Clothing', 50),
(3, 'Coffee Mug', 14.99, 'Home', 200),
(4, 'Running Shoes', 120.00, 'Sports', 30),
(5, 'Sci-Fi Novel', 9.99, 'Books', 12);

INSERT INTO orders (id, customer_id, total, status) VALUES
(1, 1, 44.98, 'completed'),
(2, 2, 89.99, 'pending'),
(3, 3, 14.99, 'completed'),
(4, 1, 120.00, 'shipped'),
(5, 5, 39.98, 'completed');

INSERT INTO order_items (id, order_id, product_id, qty, unit_price) VALUES
(1, 1, 1, 1, 29.99),
(2, 1, 3, 1, 14.99),
(3, 2, 2, 1, 89.99),
(4, 3, 3, 1, 14.99),
(5, 4, 4, 1, 120.00),
(6, 5, 1, 1, 29.99),
(7, 5, 5, 1, 9.99);
