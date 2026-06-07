-- Blog Database Schema
-- Seed data included for local SQLite testing

CREATE TABLE authors (
  id INT PRIMARY KEY,
  name VARCHAR(100) NOT NULL,
  email VARCHAR(100) UNIQUE,
  bio TEXT
);

CREATE TABLE posts (
  id INT PRIMARY KEY,
  title VARCHAR(200) NOT NULL,
  content TEXT,
  author_id INT,
  published_at DATETIME,
  views INT DEFAULT 0,
  status VARCHAR(20) DEFAULT 'draft',
  FOREIGN KEY (author_id) REFERENCES authors(id)
);

CREATE TABLE comments (
  id INT PRIMARY KEY,
  post_id INT,
  author_name VARCHAR(100) NOT NULL,
  body TEXT NOT NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (post_id) REFERENCES posts(id) ON DELETE CASCADE
);

CREATE TABLE tags (
  id INT PRIMARY KEY,
  post_id INT,
  tag VARCHAR(50) NOT NULL,
  FOREIGN KEY (post_id) REFERENCES posts(id) ON DELETE CASCADE
);

-- Seed Data
INSERT INTO authors (id, name, email, bio) VALUES
(1, 'Alice Green', 'alice@example.com', 'Staff writer focusing on backend engineering and cloud deployments.'),
(2, 'Bob Smith', 'bob@example.com', 'Tech lead and database architect. Loves query optimization.'),
(3, 'Charlie Brown', 'charlie@example.com', 'UX designer turned frontend developer. Passionate about interfaces.');

INSERT INTO posts (id, title, content, author_id, published_at, views, status) VALUES
(1, 'Intro to SQL and Joins', 'Today we are looking at SQLite joins...', 2, '2026-01-15 10:00:00', 1234, 'published'),
(2, 'Modern Web UI with Glassmorphism', 'Design trends in 2026 emphasize depth...', 3, '2026-02-20 14:30:00', 890, 'published'),
(3, 'Python Best Practices for APIs', 'Structuring your FastAPI routes...', 1, '2026-03-05 09:15:00', 1450, 'published'),
(4, 'Deep Dive into LLM Fine-Tuning', 'In this post, we discuss QLoRA configs...', 2, '2026-06-01 12:00:00', 50, 'published'),
(5, 'Future of Frontend Frameworks', 'Will single page apps survive...', 3, '2026-06-07 17:00:00', 10, 'draft');

INSERT INTO comments (id, post_id, author_name, body) VALUES
(1, 1, 'Emily Watson', 'Great explanation of LEFT vs INNER join! Very helpful.'),
(2, 1, 'Frank Castle', 'Is there any performance difference in SQLite for cross joins?'),
(3, 3, 'Grace Hopper', 'FastAPI has been a game changer for our backend microservices.'),
(4, 3, 'Heisenberg', 'Make sure to mention Pydantic v2 performance updates!'),
(5, 4, 'Ian Malcolm', 'Fine-tuning is great, but RAG is often what people actually need.');

INSERT INTO tags (id, post_id, tag) VALUES
(1, 1, 'sql'),
(2, 1, 'databases'),
(3, 2, 'design'),
(4, 2, 'css'),
(5, 3, 'python'),
(6, 3, 'fastapi'),
(7, 4, 'ml'),
(8, 4, 'llm');
