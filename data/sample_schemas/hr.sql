-- HR / Corporate Database Schema
-- Seed data included for local SQLite testing

CREATE TABLE departments (
  id INT PRIMARY KEY,
  name VARCHAR(100) NOT NULL,
  manager_id INT,
  budget FLOAT CHECK (budget >= 0),
  location VARCHAR(50)
);

CREATE TABLE employees (
  id INT PRIMARY KEY,
  name VARCHAR(100) NOT NULL,
  department_id INT,
  salary FLOAT CHECK (salary >= 0),
  hire_date DATE,
  role VARCHAR(50),
  FOREIGN KEY (department_id) REFERENCES departments(id)
);

CREATE TABLE performance_reviews (
  id INT PRIMARY KEY,
  employee_id INT,
  score FLOAT CHECK (score BETWEEN 1.0 AND 5.0),
  review_date DATE,
  reviewer_id INT,
  FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE CASCADE,
  FOREIGN KEY (reviewer_id) REFERENCES employees(id)
);

-- Seed Data
INSERT INTO departments (id, name, manager_id, budget, location) VALUES
(1, 'Engineering', 2, 500000.0, 'San Francisco'),
(2, 'Sales', 5, 300000.0, 'New York'),
(3, 'HR', 3, 120000.0, 'Chicago');

INSERT INTO employees (id, name, department_id, salary, hire_date, role) VALUES
(1, 'Alice Green', 1, 95000.0, '2022-03-15', 'Senior Developer'),
(2, 'Bob Smith', 1, 125000.0, '2020-01-10', 'Engineering Director'),
(3, 'Charlie Brown', 3, 65000.0, '2024-05-01', 'HR Coordinator'),
(4, 'Diana Prince', 2, 85000.0, '2023-08-20', 'Account Executive'),
(5, 'Evan Wright', 2, 110000.0, '2021-11-12', 'Sales Manager');

-- Update department manager references now that employees exist
UPDATE departments SET manager_id = 2 WHERE id = 1;
UPDATE departments SET manager_id = 5 WHERE id = 2;
UPDATE departments SET manager_id = 3 WHERE id = 3;

INSERT INTO performance_reviews (id, employee_id, score, review_date, reviewer_id) VALUES
(1, 1, 4.2, '2025-12-01', 2),
(2, 2, 4.8, '2025-12-05', 5),
(3, 3, 3.8, '2025-12-10', 2),
(4, 4, 4.0, '2025-12-15', 5),
(5, 5, 4.5, '2025-12-20', 2);
