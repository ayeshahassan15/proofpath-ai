"""Illustrative job descriptions written by the ProofPath team (not real postings).

Used to cross-check track requirements and as evaluation data for skill extraction.
"""

JOB_DESCRIPTIONS = [
    {"track": "data-analyst", "title": "Junior Data Analyst (sample)",
     "body": "We are looking for a junior data analyst to support our sales team. You will write SQL queries "
             "against our PostgreSQL warehouse, clean and combine data in Excel and Python (pandas), build Power BI "
             "dashboards, and present insights to managers. Requirements: strong SQL (joins, aggregation), "
             "experience with Excel pivot tables, basic statistics, clear written communication. Nice to have: "
             "Python, data visualization libraries, Git.",
     "skills": ["sql", "excel", "python", "pandas", "power-bi", "dashboard-development", "statistics",
                "data-storytelling", "data-visualization", "git", "data-cleaning"]},
    {"track": "data-analyst", "title": "Business Data Analyst (sample)",
     "body": "Help product teams understand customer behaviour. Analyse retention and conversion, define KPIs, run "
             "exploratory analyses in Python, and communicate recommendations. Requirements: SQL, pandas, "
             "exploratory data analysis, A/B testing basics, stakeholder communication.",
     "skills": ["sql", "pandas", "eda", "statistics", "business-analysis", "data-storytelling", "python"]},
    {"track": "python-backend-developer", "title": "Junior Python Backend Engineer (sample)",
     "body": "Build REST APIs with FastAPI and PostgreSQL. You will design endpoints and database tables, implement "
             "authentication and role-based authorization, write pytest tests and ship services in Docker through "
             "CI/CD. Requirements: Python, REST, SQL, Git, testing. Nice to have: Flask, OpenAPI documentation.",
     "skills": ["python", "fastapi", "rest-apis", "postgresql", "sql", "authentication", "authorization", "testing",
                "docker", "git", "deployment", "flask", "api-documentation"]},
    {"track": "python-backend-developer", "title": "Backend Developer — Internal Tools (sample)",
     "body": "Maintain internal APIs used by operations. Debug production issues, improve error handling, add "
             "tests, and document endpoints. Requirements: Python OOP, data structures, SQL, error handling, "
             "testing, Git.",
     "skills": ["python", "oop", "data-structures", "sql", "error-handling", "testing", "git", "api-documentation"]},
    {"track": "junior-ml-engineer", "title": "Junior Machine Learning Engineer (sample)",
     "body": "Train, evaluate and deploy models for churn and demand prediction. Prepare data with pandas, build "
             "scikit-learn pipelines, choose evaluation metrics, use cross-validation, explain predictions and serve "
             "models via FastAPI in Docker. Requirements: Python, statistics, scikit-learn, model evaluation. Nice "
             "to have: XGBoost, monitoring.",
     "skills": ["python", "pandas", "statistics", "scikit-learn", "model-evaluation", "cross-validation",
                "data-preprocessing", "model-explainability", "model-serving", "docker", "xgboost",
                "model-monitoring", "ml-pipelines"]},
    {"track": "junior-ml-engineer", "title": "ML Engineer, Analytics Platform (sample)",
     "body": "Work on classification and clustering models. Engineer features, avoid data leakage, compare "
             "algorithms, and monitor deployed models for drift. Requirements: NumPy, pandas, supervised and "
             "unsupervised learning, feature engineering, linear algebra fundamentals.",
     "skills": ["numpy", "pandas", "supervised-learning", "unsupervised-learning", "classification", "clustering",
                "feature-engineering", "linear-algebra", "model-monitoring", "data-preprocessing"]},
]
