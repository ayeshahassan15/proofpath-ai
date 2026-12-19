"""Curated challenge templates (human-written). Each is validated against ChallengeSpec at seed time.

SQL expected results are computed at seed time by running the trusted reference query against the challenge
dataset with SQLite — never learner code.
"""

from __future__ import annotations

DA, BE, ML = "data-analyst", "python-backend-developer", "junior-ml-engineer"

SALES_SETUP = """
CREATE TABLE customers (customer_id INTEGER PRIMARY KEY, name TEXT, country TEXT, signup_date TEXT);
CREATE TABLE orders (order_id INTEGER PRIMARY KEY, customer_id INTEGER, order_date TEXT, amount REAL, status TEXT);
INSERT INTO customers VALUES
 (1,'Amina','PK','2024-01-05'),(2,'Bruno','BR','2024-01-20'),(3,'Chen','CN','2024-02-11'),
 (4,'Divya','IN','2024-02-28'),(5,'Elif','TR','2024-03-03'),(6,'Farah','AE','2024-03-15');
INSERT INTO orders VALUES
 (101,1,'2024-01-10',120.0,'completed'),(102,1,'2024-02-14',80.0,'completed'),(103,2,'2024-01-25',200.0,'completed'),
 (104,3,'2024-02-15',50.0,'refunded'),(105,3,'2024-03-01',75.5,'completed'),(106,4,'2024-03-05',300.0,'completed'),
 (107,4,'2024-03-20',NULL,'pending'),(108,5,'2024-03-09',60.0,'completed'),(109,1,'2024-03-22',40.0,'completed'),
 (110,2,'2024-03-30',150.0,'cancelled');
"""

SALES_CSV = """order_id,customer,order_date,region,units,unit_price
1001,Amina,2024-01-03,North,3,19.99
1002,Bruno,2024-01-03,South,,24.50
1003,Chen,2024-01-04,north,2,19.99
1003,Chen,2024-01-04,north,2,19.99
1004,Divya,2024-01-05,East,5,
1005,Elif,2024-01-06,West,1,99.00
1006,Farah,2024-01-06,South,-2,24.50
1007,Gabriel,2024-01-07,East,4,12.00
"""

CHURN_CSV = """customer_id,tenure_months,monthly_fee,support_tickets,plan,cancellation_date,churned
1,24,30,0,basic,,0
2,3,55,4,premium,2024-03-02,1
3,12,30,1,basic,,0
4,1,55,6,premium,2024-01-15,1
5,36,80,0,business,,0
6,6,30,3,basic,2024-02-20,1
"""

TEMPLATES: list[dict] = [
    # ======================================================== DATA ANALYST
    {
        "slug": "da-sql-monthly-revenue", "track": DA,
        "spec": {
            "title": "Monthly revenue from completed orders",
            "description": "Finance wants revenue per month, counting only completed orders.",
            "learning_objective": "Aggregate with GROUP BY on a derived month and filter by status.",
            "challenge_type": "sql", "skill_slug": "sql", "difficulty": 2, "language": "sql",
            "instructions": "Write a query that returns two columns, `month` (format YYYY-MM) and `revenue` "
                            "(sum of `amount` rounded to 2 decimals) for orders with status 'completed', ordered by month.",
            "starter_code": "SELECT\n  -- your query here\nFROM orders;",
            "files": [{"name": "schema.sql", "content": SALES_SETUP.split("INSERT")[0].strip(),
                       "description": "Tables available to your query (SQLite dialect)."}],
            "time_estimate_minutes": 15,
            "hints": ["SQLite's substr(order_date, 1, 7) or strftime('%Y-%m', order_date) gives the month.",
                      "Filter before you aggregate."],
            "reference_concepts": ["GROUP BY", "WHERE vs HAVING", "date functions"],
            "rubric": [{"criterion": "Correct result set", "description": "Rows match the expected output.",
                        "weight": 1.0, "method": "tests"}],
            "hidden": {"sql_setup": SALES_SETUP, "order_matters": True,
                       "reference_sql": "SELECT substr(order_date,1,7) AS month, ROUND(SUM(amount),2) AS revenue "
                                        "FROM orders WHERE status='completed' GROUP BY month ORDER BY month"},
        },
    },
    {
        "slug": "da-sql-repeat-customers", "track": DA,
        "spec": {
            "title": "Find repeat customers",
            "description": "Marketing wants to thank customers who completed more than one order.",
            "learning_objective": "Join tables and filter aggregated groups with HAVING.",
            "challenge_type": "sql", "skill_slug": "sql", "difficulty": 2, "language": "sql",
            "instructions": "Return `name` and `completed_orders` for customers with at least 2 completed orders, "
                            "ordered by completed_orders descending then name.",
            "starter_code": "SELECT c.name\nFROM customers c\nJOIN orders o ON ...",
            "files": [{"name": "schema.sql", "content": SALES_SETUP.split("INSERT")[0].strip(),
                       "description": "Tables available (SQLite)."}],
            "hints": ["HAVING filters after GROUP BY."], "reference_concepts": ["JOIN", "HAVING"],
            "rubric": [{"criterion": "Correct result set", "description": "Rows match.", "weight": 1.0,
                        "method": "tests"}],
            "hidden": {"sql_setup": SALES_SETUP, "order_matters": True,
                       "reference_sql": "SELECT c.name, COUNT(*) AS completed_orders FROM customers c JOIN orders o "
                                        "ON o.customer_id=c.customer_id WHERE o.status='completed' GROUP BY c.name "
                                        "HAVING COUNT(*)>=2 ORDER BY completed_orders DESC, c.name"},
        },
    },
    {
        "slug": "da-sql-running-total", "track": DA,
        "spec": {
            "title": "Running revenue per customer (window functions)",
            "description": "Show how each customer's lifetime spend grows over time.",
            "learning_objective": "Use window functions with PARTITION BY and ORDER BY.",
            "challenge_type": "sql", "skill_slug": "sql", "difficulty": 3, "language": "sql",
            "instructions": "For completed orders only, return `customer_id`, `order_id`, `order_date` and "
                            "`running_total` (cumulative sum of amount per customer by order_date). Order by "
                            "customer_id, order_date.",
            "files": [{"name": "schema.sql", "content": SALES_SETUP.split("INSERT")[0].strip(),
                       "description": "Tables available (SQLite 3.25+ supports window functions)."}],
            "hints": ["SUM(amount) OVER (PARTITION BY ... ORDER BY ...)"],
            "reference_concepts": ["window functions"],
            "rubric": [{"criterion": "Correct result set", "description": "Rows match.", "weight": 1.0,
                        "method": "tests"}],
            "hidden": {"sql_setup": SALES_SETUP, "order_matters": True,
                       "reference_sql": "SELECT customer_id, order_id, order_date, SUM(amount) OVER (PARTITION BY "
                                        "customer_id ORDER BY order_date) AS running_total FROM orders WHERE "
                                        "status='completed' ORDER BY customer_id, order_date"},
        },
    },
    {
        "slug": "da-cleaning-sales-dataset", "track": DA,
        "spec": {
            "title": "Audit and clean a messy sales export",
            "description": "A regional sales export has quality problems. Find them and describe how you would fix "
                           "each one before calculating revenue.",
            "learning_objective": "Identify missing values, duplicates, inconsistent categories and invalid values, "
                                  "and justify cleaning decisions.",
            "challenge_type": "dataset_analysis", "skill_slug": "data-cleaning", "difficulty": 2,
            "instructions": "Open `sales.csv`. List every data-quality issue you find (with row/order ids), state how "
                            "you would handle each one and why, and give the total revenue (units × unit_price) "
                            "after your cleaning, stating your assumptions.",
            "files": [{"name": "sales.csv", "content": SALES_CSV, "description": "Raw export (8 data rows)."}],
            "deliverables": ["List of issues with ids", "Handling decision and justification for each",
                             "Revenue after cleaning with assumptions"],
            "time_estimate_minutes": 25,
            "hints": ["Look at casing in categorical columns.", "Check for exact duplicate rows.",
                      "Can units be negative?"],
            "reference_concepts": ["missing values", "duplicates", "validation rules"],
            "rubric": [
                {"criterion": "Issues identified", "description": "Finds the planted issues.", "weight": 0.4},
                {"criterion": "Justified decisions", "description": "Each fix is reasonable and explained.",
                 "weight": 0.35},
                {"criterion": "Revenue and assumptions", "description": "Revenue consistent with stated cleaning.",
                 "weight": 0.25},
            ],
            "hidden": {
                "key_points": [
                    "Order 1002 has missing units", "Order 1003 appears twice (exact duplicate)",
                    "Region casing is inconsistent ('north' vs 'North')", "Order 1004 has missing unit_price",
                    "Order 1006 has negative units (-2), invalid or a return",
                    "Revenue must state how missing/invalid rows were treated",
                ],
                "reference_answer": "Dropping 1002/1004/1006 and the duplicate of 1003: 3*19.99 + 2*19.99 + 99 + "
                                    "4*12 = 246.95.",
            },
        },
    },
    {
        "slug": "da-mcq-mean-median", "track": DA,
        "spec": {
            "title": "Choosing a summary statistic",
            "description": "Order values are heavily right-skewed because of a few very large orders.",
            "learning_objective": "Choose robust summary statistics for skewed data.",
            "challenge_type": "mcq", "skill_slug": "statistics", "difficulty": 1,
            "instructions": "Which statistic best describes a 'typical' order value?",
            "options": [{"id": "a", "text": "Mean"}, {"id": "b", "text": "Median"},
                        {"id": "c", "text": "Maximum"}, {"id": "d", "text": "Standard deviation"}],
            "time_estimate_minutes": 3, "reference_concepts": ["skewness", "robust statistics"],
            "rubric": [{"criterion": "Correct option", "description": "Selects the right answer.", "weight": 1.0,
                        "method": "exact"}],
            "hidden": {"correct_option": "b", "reference_answer": "The median is robust to extreme values."},
        },
    },
    {
        "slug": "da-mcq-chart-choice", "track": DA,
        "spec": {
            "title": "Pick the right chart",
            "description": "You need to show how monthly revenue changed over 24 months.",
            "learning_objective": "Match chart types to analytical questions.",
            "challenge_type": "mcq", "skill_slug": "data-visualization", "difficulty": 1,
            "instructions": "Which chart is most appropriate?",
            "options": [{"id": "a", "text": "Pie chart"}, {"id": "b", "text": "Line chart"},
                        {"id": "c", "text": "Scatter plot of revenue vs customer id"},
                        {"id": "d", "text": "3D bar chart"}],
            "time_estimate_minutes": 2,
            "rubric": [{"criterion": "Correct option", "description": "Selects the right answer.", "weight": 1.0,
                        "method": "exact"}],
            "hidden": {"correct_option": "b"},
        },
    },
    {
        "slug": "da-story-retention", "track": DA,
        "spec": {
            "title": "Explain a retention drop to a manager",
            "description": "Month-2 retention fell from 42% to 31% after a pricing change, mostly among customers "
                           "acquired through paid ads. Organic customers are unchanged.",
            "learning_objective": "Communicate an insight with evidence, a recommendation and caveats.",
            "challenge_type": "scenario", "skill_slug": "data-storytelling", "difficulty": 2,
            "instructions": "Write a short message (120–250 words) to a non-technical manager explaining what "
                            "happened, what it might mean, what you recommend, and what you still need to check.",
            "time_estimate_minutes": 15,
            "rubric": [
                {"criterion": "Clear takeaway", "description": "States the main finding plainly.", "weight": 0.3},
                {"criterion": "Evidence and segmentation", "description": "Uses the numbers and the paid vs organic "
                                                                          "split correctly.", "weight": 0.3},
                {"criterion": "Recommendation", "description": "Actionable next step.", "weight": 0.2},
                {"criterion": "Caveats", "description": "Notes correlation vs causation / data still needed.",
                 "weight": 0.2},
            ],
            "hidden": {"key_points": [
                "Retention fell 11 percentage points (42% to 31%)", "The drop is concentrated in paid-ads customers",
                "Timing coincides with the pricing change but causation is not proven",
                "Recommends a concrete next step (e.g. analyse paid cohort, test pricing, review ad targeting)",
                "Names data still needed to confirm"]},
        },
    },
    {
        "slug": "da-python-clean-function", "track": DA,
        "spec": {
            "title": "Normalise region names",
            "description": "Region labels arrive with random casing and stray spaces.",
            "learning_objective": "Write a small, tested data-cleaning function in Python.",
            "challenge_type": "code", "skill_slug": "python", "difficulty": 1, "language": "python",
            "instructions": "Implement `normalize_region(value)` that strips whitespace and returns Title Case. "
                            "Return `None` for None or empty/blank strings.",
            "starter_code": "def normalize_region(value):\n    # your code here\n    pass\n",
            "visible_tests": [{"name": "basic", "code": "assert normalize_region('  north ') == 'North'"}],
            "time_estimate_minutes": 8,
            "rubric": [{"criterion": "Hidden tests", "description": "Passes edge cases.", "weight": 0.85,
                        "method": "tests"},
                       {"criterion": "Code quality", "description": "Readable, no unsafe constructs.",
                        "weight": 0.15, "method": "static"}],
            "hidden": {"tests": [
                {"name": "strip and title", "code": "assert normalize_region('  north ') == 'North'"},
                {"name": "upper", "code": "assert normalize_region('SOUTH') == 'South'"},
                {"name": "multiword", "code": "assert normalize_region('north east') == 'North East'"},
                {"name": "none", "code": "assert normalize_region(None) is None"},
                {"name": "blank", "code": "assert normalize_region('   ') is None"},
            ]},
        },
    },
    # ======================================================== BACKEND
    {
        "slug": "be-python-word-frequency", "track": BE,
        "spec": {
            "title": "Top-k word frequency",
            "description": "Implement a utility used by a search service.",
            "learning_objective": "Use dictionaries/Counter and sorting with tie-breaking.",
            "challenge_type": "code", "skill_slug": "python", "difficulty": 2, "language": "python",
            "instructions": "Implement `top_words(text, k)` returning a list of `(word, count)` for the k most "
                            "frequent words. Words are lowercase sequences of letters a-z (ignore punctuation and "
                            "digits). Ties are broken alphabetically. If k <= 0 return an empty list.",
            "starter_code": "def top_words(text: str, k: int) -> list[tuple[str, int]]:\n    pass\n",
            "visible_tests": [{"name": "example", "code": "assert top_words('a b a', 1) == [('a', 2)]"}],
            "hints": ["re.findall(r'[a-z]+', text.lower())", "sorted(..., key=lambda x: (-x[1], x[0]))"],
            "reference_concepts": ["collections.Counter", "sorting keys"],
            "rubric": [{"criterion": "Hidden tests", "description": "Correct on edge cases.", "weight": 0.85,
                        "method": "tests"},
                       {"criterion": "Code quality", "description": "Readable and safe.", "weight": 0.15,
                        "method": "static"}],
            "hidden": {"tests": [
                {"name": "basic", "code": "assert top_words('a b a', 1) == [('a', 2)]"},
                {"name": "punctuation", "code": "assert top_words('Hi, hi! HI? yo.', 2) == [('hi', 3), ('yo', 1)]"},
                {"name": "ties alphabetical", "code": "assert top_words('b a c', 2) == [('a', 1), ('b', 1)]"},
                {"name": "k zero", "code": "assert top_words('a a', 0) == []"},
                {"name": "digits ignored", "code": "assert top_words('abc123 abc', 1) == [('abc', 2)]"},
                {"name": "k larger", "code": "assert top_words('x', 5) == [('x', 1)]"},
            ]},
        },
    },
    {
        "slug": "be-debug-pagination", "track": BE,
        "spec": {
            "title": "Fix the off-by-one pagination bug",
            "description": "Users report that page 2 repeats the last item of page 1 and the final page is empty.",
            "learning_objective": "Debug incorrect slicing logic and validate inputs.",
            "challenge_type": "debugging", "skill_slug": "rest-apis", "difficulty": 2, "language": "python",
            "instructions": "Fix `paginate(items, page, page_size)` so pages are 1-indexed, non-overlapping, and "
                            "return a dict {'items', 'page', 'total', 'pages'}. Raise ValueError for page < 1 or "
                            "page_size < 1 or page_size > 100.",
            "starter_code": "import math\n\ndef paginate(items, page, page_size):\n    start = (page - 1) * page_size - 1\n"
                            "    end = start + page_size\n    return {'items': items[start:end], 'page': page,\n"
                            "            'total': len(items), 'pages': len(items) // page_size}\n",
            "hints": ["What is `start` for page 1?", "Use math.ceil for the page count."],
            "reference_concepts": ["slicing", "input validation", "pagination"],
            "rubric": [{"criterion": "Hidden tests", "description": "All behaviours correct.", "weight": 0.85,
                        "method": "tests"},
                       {"criterion": "Code quality", "description": "Clear and safe.", "weight": 0.15,
                        "method": "static"}],
            "hidden": {"tests": [
                {"name": "page 1", "code": "assert paginate(list(range(5)), 1, 2)['items'] == [0, 1]"},
                {"name": "page 2", "code": "assert paginate(list(range(5)), 2, 2)['items'] == [2, 3]"},
                {"name": "last page", "code": "assert paginate(list(range(5)), 3, 2)['items'] == [4]"},
                {"name": "pages count", "code": "assert paginate(list(range(5)), 1, 2)['pages'] == 3"},
                {"name": "empty", "code": "r = paginate([], 1, 10)\nassert r['items'] == [] and r['pages'] == 0"},
                {"name": "invalid page", "code": "try:\n    paginate([1], 0, 10)\n    "
                                                 "raise AssertionError('expected ValueError')\nexcept ValueError:\n    pass"},
                {"name": "page size limit", "code": "try:\n    paginate([1], 1, 101)\n    raise AssertionError("
                                                    "'expected ValueError')\nexcept ValueError:\n    pass"},
            ]},
        },
    },
    {
        "slug": "be-debug-fastapi-endpoint", "track": BE,
        "spec": {
            "title": "Repair a broken FastAPI create-item handler",
            "description": "A `POST /items` handler accepts negative prices, crashes on duplicate names and returns "
                           "200 instead of 201.",
            "learning_objective": "Validate input, handle errors and use correct status codes.",
            "challenge_type": "debugging", "skill_slug": "fastapi", "difficulty": 2, "language": "python",
            "instructions": "The handler logic is extracted into `create_item(store, payload)` so it can be tested "
                            "without a server. Fix it so that: it returns `(201, item)` on success where item has "
                            "keys id, name, price; returns `(422, {'error': ...})` if name is blank or price is not "
                            "a positive number; returns `(409, {'error': ...})` if the name already exists "
                            "(case-insensitive). `store` is a dict mapping id -> item; ids start at 1.",
            "starter_code": "def create_item(store, payload):\n    item = {'id': len(store), 'name': payload['name'],\n"
                            "            'price': payload['price']}\n    store[item['id']] = item\n"
                            "    return 200, item\n",
            "hints": ["payload may be missing keys.", "Normalise names before comparing."],
            "reference_concepts": ["HTTP 201/409/422", "validation"],
            "rubric": [{"criterion": "Hidden tests", "description": "All behaviours correct.", "weight": 0.85,
                        "method": "tests"},
                       {"criterion": "Code quality", "description": "Clear and safe.", "weight": 0.15,
                        "method": "static"}],
            "hidden": {"tests": [
                {"name": "creates", "code": "s={}\ncode,item=create_item(s,{'name':'Pen','price':2.5})\n"
                                            "assert code==201 and item=={'id':1,'name':'Pen','price':2.5} and 1 in s"},
                {"name": "second id", "code": "s={}\ncreate_item(s,{'name':'A','price':1})\n"
                                              "assert create_item(s,{'name':'B','price':1})[1]['id']==2"},
                {"name": "negative price", "code": "assert create_item({},{'name':'A','price':-1})[0]==422"},
                {"name": "zero price", "code": "assert create_item({},{'name':'A','price':0})[0]==422"},
                {"name": "string price", "code": "assert create_item({},{'name':'A','price':'abc'})[0]==422"},
                {"name": "blank name", "code": "assert create_item({},{'name':'  ','price':1})[0]==422"},
                {"name": "missing key", "code": "assert create_item({},{'name':'A'})[0]==422"},
                {"name": "duplicate", "code": "s={}\ncreate_item(s,{'name':'Pen','price':1})\n"
                                              "assert create_item(s,{'name':'pen','price':2})[0]==409 and len(s)==1"},
            ]},
        },
    },
    {
        "slug": "be-sql-schema-design", "track": BE,
        "spec": {
            "title": "Design tables for a course enrolment API",
            "description": "An API manages students, courses and enrolments (a student can enrol once per course).",
            "learning_objective": "Design a normalised relational schema with keys and constraints.",
            "challenge_type": "explanation", "skill_slug": "postgresql", "difficulty": 2,
            "instructions": "Write the CREATE TABLE statements (PostgreSQL) and briefly justify keys, constraints "
                            "and indexes.",
            "time_estimate_minutes": 20,
            "rubric": [
                {"criterion": "Normalised structure", "description": "Separate students, courses, enrolments.",
                 "weight": 0.35},
                {"criterion": "Keys and constraints", "description": "PKs, FKs, unique(student, course), NOT NULL.",
                 "weight": 0.4},
                {"criterion": "Justification", "description": "Explains indexes and choices.", "weight": 0.25},
            ],
            "hidden": {"key_points": [
                "students, courses and enrolments tables", "primary keys on each table",
                "enrolments has foreign keys to students and courses",
                "UNIQUE (student_id, course_id) prevents double enrolment", "NOT NULL on required columns",
                "index or justification for lookups by course or student"]},
        },
    },
    {
        "slug": "be-mcq-status-code", "track": BE,
        "spec": {
            "title": "Status code for a missing resource",
            "description": "GET /orders/42 is requested but order 42 does not belong to the authenticated user.",
            "learning_objective": "Choose status codes that do not leak information.",
            "challenge_type": "mcq", "skill_slug": "authorization", "difficulty": 2,
            "instructions": "Which response is the safest default?",
            "options": [{"id": "a", "text": "200 with an empty body"}, {"id": "b", "text": "401 Unauthorized"},
                        {"id": "c", "text": "404 Not Found"}, {"id": "d", "text": "500 Internal Server Error"}],
            "time_estimate_minutes": 3,
            "rubric": [{"criterion": "Correct option", "description": "Selects the right answer.", "weight": 1.0,
                        "method": "exact"}],
            "hidden": {"correct_option": "c", "reference_answer": "404 avoids confirming that the resource exists; "
                                                                  "403 is also defensible but reveals existence."},
        },
    },
    {
        "slug": "be-short-password-storage", "track": BE,
        "spec": {
            "title": "How should passwords be stored?",
            "description": "A teammate proposes storing SHA-256(password) in the users table.",
            "learning_objective": "Explain secure password storage.",
            "challenge_type": "short_answer", "skill_slug": "authentication", "difficulty": 2,
            "instructions": "In 3–6 sentences, explain what is wrong with the proposal and what to do instead.",
            "time_estimate_minutes": 8,
            "rubric": [{"criterion": "Technical correctness", "description": "Accurate security reasoning.",
                        "weight": 0.7},
                       {"criterion": "Completeness", "description": "Covers the key points.", "weight": 0.3}],
            "hidden": {"key_points": [
                "Fast hashes like SHA-256 are vulnerable to brute force / GPU cracking",
                "Use a slow, salted password hashing algorithm (Argon2id, bcrypt or scrypt)",
                "Salts are unique per password (handled by these algorithms)",
                "Never store or log plaintext passwords"]},
        },
    },
    {
        "slug": "be-python-validate-email-list", "track": BE,
        "spec": {
            "title": "Deduplicate and validate sign-up emails",
            "description": "A bulk-import endpoint receives messy email lists.",
            "learning_objective": "Write robust input-cleaning code with sets and simple validation.",
            "challenge_type": "code", "skill_slug": "error-handling", "difficulty": 1, "language": "python",
            "instructions": "Implement `clean_emails(raw)` taking a list of strings and returning a sorted list of "
                            "unique, lowercase, stripped emails that contain exactly one '@' with non-empty parts "
                            "and a '.' in the domain part. Non-string entries are skipped.",
            "starter_code": "def clean_emails(raw):\n    pass\n",
            "visible_tests": [{"name": "example", "code": "assert clean_emails([' A@x.io', 'a@x.io']) == ['a@x.io']"}],
            "rubric": [{"criterion": "Hidden tests", "description": "Correct.", "weight": 0.85, "method": "tests"},
                       {"criterion": "Code quality", "description": "Clear.", "weight": 0.15, "method": "static"}],
            "hidden": {"tests": [
                {"name": "dedupe", "code": "assert clean_emails([' A@x.io', 'a@x.io']) == ['a@x.io']"},
                {"name": "invalid", "code": "assert clean_emails(['a@@x.io','@x.io','a@x','b@y.org']) == ['b@y.org']"},
                {"name": "non strings", "code": "assert clean_emails([None, 5, 'c@d.co']) == ['c@d.co']"},
                {"name": "sorted", "code": "assert clean_emails(['z@a.io','b@a.io']) == ['b@a.io','z@a.io']"},
            ]},
        },
    },
    # ======================================================== ML
    {
        "slug": "ml-leakage-scenario", "track": ML,
        "spec": {
            "title": "Spot the data leakage",
            "description": "A churn model reaches 99% accuracy. The dataset is attached.",
            "learning_objective": "Detect target leakage and identify the target variable.",
            "challenge_type": "dataset_analysis", "skill_slug": "data-preprocessing", "difficulty": 2,
            "instructions": "Using `churn.csv`, identify the target variable, explain which feature leaks the target "
                            "and why, and describe how you would split and preprocess the data to avoid leakage.",
            "files": [{"name": "churn.csv", "content": CHURN_CSV, "description": "Sample of the training data."}],
            "time_estimate_minutes": 15,
            "rubric": [
                {"criterion": "Target identified", "description": "Names the target correctly.", "weight": 0.2},
                {"criterion": "Leakage explained", "description": "Identifies the leaking feature and why.",
                 "weight": 0.5},
                {"criterion": "Prevention", "description": "Correct split/preprocessing order.", "weight": 0.3},
            ],
            "hidden": {"key_points": [
                "The target variable is `churned`",
                "`cancellation_date` leaks the target: it only exists after a customer churns",
                "Remove features not available at prediction time",
                "Split before fitting preprocessing (fit scalers/encoders on training data only, e.g. in a Pipeline)",
                "Accuracy alone is misleading; validate with an appropriate metric"]},
        },
    },
    {
        "slug": "ml-mcq-imbalanced-metric", "track": ML,
        "spec": {
            "title": "Metric for rare fraud",
            "description": "Only 0.5% of transactions are fraudulent; missing fraud is very costly.",
            "learning_objective": "Select evaluation metrics for imbalanced problems.",
            "challenge_type": "mcq", "skill_slug": "model-evaluation", "difficulty": 2,
            "instructions": "Which metric should you prioritise when comparing models?",
            "options": [{"id": "a", "text": "Accuracy"}, {"id": "b", "text": "Recall (with precision monitored)"},
                        {"id": "c", "text": "R²"}, {"id": "d", "text": "Mean absolute error"}],
            "time_estimate_minutes": 3,
            "rubric": [{"criterion": "Correct option", "description": "Selects the right answer.", "weight": 1.0,
                        "method": "exact"}],
            "hidden": {"correct_option": "b"},
        },
    },
    {
        "slug": "ml-python-confusion-metrics", "track": ML,
        "spec": {
            "title": "Precision, recall and F1 from scratch",
            "description": "Implement metrics without scikit-learn to show you understand them.",
            "learning_objective": "Compute classification metrics from a confusion matrix.",
            "challenge_type": "code", "skill_slug": "model-evaluation", "difficulty": 2, "language": "python",
            "instructions": "Implement `binary_metrics(y_true, y_pred)` returning a dict with keys 'precision', "
                            "'recall', 'f1' (floats rounded to 3 decimals) for the positive class 1. Return 0.0 for "
                            "any metric whose denominator is zero.",
            "starter_code": "def binary_metrics(y_true, y_pred):\n    pass\n",
            "visible_tests": [{"name": "perfect", "code": "assert binary_metrics([1,0],[1,0]) == "
                                                          "{'precision': 1.0, 'recall': 1.0, 'f1': 1.0}"}],
            "reference_concepts": ["confusion matrix", "precision", "recall", "F1"],
            "rubric": [{"criterion": "Hidden tests", "description": "Correct.", "weight": 0.85, "method": "tests"},
                       {"criterion": "Code quality", "description": "Clear.", "weight": 0.15, "method": "static"}],
            "hidden": {"tests": [
                {"name": "perfect", "code": "assert binary_metrics([1,0],[1,0]) == "
                                            "{'precision': 1.0, 'recall': 1.0, 'f1': 1.0}"},
                {"name": "mixed", "code": "m = binary_metrics([1,1,1,0,0],[1,0,1,1,0])\n"
                                          "assert m == {'precision': 0.667, 'recall': 0.667, 'f1': 0.667}"},
                {"name": "no positives predicted", "code": "assert binary_metrics([1,0],[0,0]) == "
                                                           "{'precision': 0.0, 'recall': 0.0, 'f1': 0.0}"},
                {"name": "asymmetric", "code": "m = binary_metrics([1,1,0,0],[1,1,1,1])\n"
                                               "assert m == {'precision': 0.5, 'recall': 1.0, 'f1': 0.667}"},
            ]},
        },
    },
    {
        "slug": "ml-python-train-test-split", "track": ML,
        "spec": {
            "title": "A reproducible stratified split",
            "description": "Write a split helper that keeps class proportions.",
            "learning_objective": "Understand stratification and reproducibility.",
            "challenge_type": "code", "skill_slug": "cross-validation", "difficulty": 3, "language": "python",
            "instructions": "Implement `stratified_split(labels, test_ratio, seed)` returning `(train_idx, test_idx)` "
                            "as sorted lists of indices. For each class, take round(n_class * test_ratio) indices "
                            "for test using `random.Random(seed).sample` on that class's indices (classes processed "
                            "in sorted order). Same seed ⇒ same output; train and test must not overlap.",
            "starter_code": "import random\n\ndef stratified_split(labels, test_ratio, seed):\n    pass\n",
            "rubric": [{"criterion": "Hidden tests", "description": "Correct.", "weight": 0.85, "method": "tests"},
                       {"criterion": "Code quality", "description": "Clear.", "weight": 0.15, "method": "static"}],
            "hidden": {"tests": [
                {"name": "sizes", "code": "tr,te = stratified_split([0]*10+[1]*10, 0.2, 1)\n"
                                          "assert len(te)==4 and len(tr)==16"},
                {"name": "no overlap", "code": "tr,te = stratified_split([0,1]*10, 0.3, 2)\n"
                                               "assert not set(tr)&set(te) and sorted(tr+te)==list(range(20))"},
                {"name": "stratified", "code": "y=[0]*8+[1]*2\ntr,te = stratified_split(y, 0.5, 3)\n"
                                               "assert sum(y[i] for i in te)==1"},
                {"name": "reproducible", "code": "assert stratified_split([0,1]*5,0.4,7)==stratified_split([0,1]*5,0.4,7)"},
                {"name": "sorted", "code": "tr,te = stratified_split([0,1]*5,0.4,7)\nassert tr==sorted(tr) and te==sorted(te)"},
            ]},
        },
    },
    {
        "slug": "ml-explain-confusion-matrix", "track": ML,
        "spec": {
            "title": "Interpret a confusion matrix",
            "description": "A loan-default model on 1,000 test applicants: TP=40, FN=60, FP=30, TN=870.",
            "learning_objective": "Interpret confusion matrices and their business impact.",
            "challenge_type": "explanation", "skill_slug": "classification", "difficulty": 2,
            "instructions": "Compute accuracy, precision and recall, explain what they mean for the lender, and "
                            "suggest one way to reduce missed defaults.",
            "time_estimate_minutes": 12,
            "rubric": [{"criterion": "Calculations", "description": "Correct metrics.", "weight": 0.4},
                       {"criterion": "Interpretation", "description": "Business meaning.", "weight": 0.4},
                       {"criterion": "Improvement", "description": "Sensible suggestion.", "weight": 0.2}],
            "hidden": {"key_points": [
                "Accuracy = 0.91", "Precision = 40/70 ≈ 0.571", "Recall = 40/100 = 0.40",
                "High accuracy is misleading because defaults are rare; 60% of defaults are missed",
                "Lower the decision threshold / reweight classes / cost-sensitive learning to raise recall"]},
        },
    },
    {
        "slug": "ml-serving-validation", "track": ML,
        "spec": {
            "title": "Validate prediction API inputs",
            "description": "A model-serving endpoint must reject bad feature payloads before calling the model.",
            "learning_objective": "Validate inputs for model serving.",
            "challenge_type": "code", "skill_slug": "model-serving", "difficulty": 2, "language": "python",
            "instructions": "Implement `validate_features(payload)` for features tenure_months (int 0–600), "
                            "monthly_fee (number > 0) and plan (one of 'basic','premium','business'). Return "
                            "`(True, cleaned)` where cleaned has exactly those keys (monthly_fee as float), or "
                            "`(False, errors)` where errors is a dict field -> message for every invalid or missing "
                            "field. Extra keys are ignored. Booleans are not valid numbers.",
            "starter_code": "def validate_features(payload):\n    pass\n",
            "rubric": [{"criterion": "Hidden tests", "description": "Correct.", "weight": 0.85, "method": "tests"},
                       {"criterion": "Code quality", "description": "Clear.", "weight": 0.15, "method": "static"}],
            "hidden": {"tests": [
                {"name": "valid", "code": "ok,c=validate_features({'tenure_months':3,'monthly_fee':30,'plan':'basic',"
                                          "'x':1})\nassert ok and c=={'tenure_months':3,'monthly_fee':30.0,'plan':'basic'}"},
                {"name": "missing", "code": "ok,e=validate_features({})\nassert not ok and set(e)=="
                                            "{'tenure_months','monthly_fee','plan'}"},
                {"name": "bad plan", "code": "ok,e=validate_features({'tenure_months':3,'monthly_fee':30,'plan':'gold'})"
                                             "\nassert not ok and set(e)=={'plan'}"},
                {"name": "range", "code": "ok,e=validate_features({'tenure_months':-1,'monthly_fee':0,'plan':'basic'})"
                                          "\nassert not ok and set(e)=={'tenure_months','monthly_fee'}"},
                {"name": "bool", "code": "ok,e=validate_features({'tenure_months':True,'monthly_fee':30,'plan':'basic'})"
                                         "\nassert not ok and 'tenure_months' in e"},
            ]},
        },
    },
    {
        "slug": "ml-short-cross-validation", "track": ML,
        "spec": {
            "title": "Why cross-validate?",
            "description": "You have 2,000 labelled rows and want to compare three models.",
            "learning_objective": "Explain cross-validation and when to use time-aware splits.",
            "challenge_type": "short_answer", "skill_slug": "cross-validation", "difficulty": 1,
            "instructions": "Explain in 3–6 sentences why you would use k-fold cross-validation here, how the final "
                            "test set should be treated, and when a random k-fold split would be wrong.",
            "time_estimate_minutes": 8,
            "rubric": [{"criterion": "Technical correctness", "description": "Accurate.", "weight": 0.7},
                       {"criterion": "Completeness", "description": "Covers key points.", "weight": 0.3}],
            "hidden": {"key_points": [
                "k-fold gives a more reliable estimate than a single split by averaging over folds",
                "Keep a held-out test set untouched until the final model choice",
                "Preprocessing must be fitted inside each fold (pipeline) to avoid leakage",
                "Time-series or grouped data need time-aware or group-aware splits instead of random k-fold"]},
        },
    },
]
