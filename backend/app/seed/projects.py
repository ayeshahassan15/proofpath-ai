"""Curated portfolio project templates (one fallback source for the Portfolio Agent).

Each template: problem, target skills, milestones with deliverables, acceptance criteria, hints and a rubric whose
weights sum to 1. Dataset guidance points to public sources by description only; the learner chooses the data.
"""

from __future__ import annotations


def M(title, instructions, deliverables, criteria, hints, skills, rubric):
    return {"title": title, "instructions": instructions, "deliverables": deliverables,
            "acceptance_criteria": criteria, "hints": hints, "skills": skills,
            "rubric": [{"criterion": c, "weight": w, "description": d} for c, w, d in rubric]}


STD_RUBRIC = [
    ("Meets acceptance criteria", 0.5, "Each acceptance criterion is met and visible in the submission."),
    ("Technical quality", 0.3, "Correct, readable, reasonably structured work."),
    ("Communication", 0.2, "Clear explanation of decisions, limitations and results."),
]

PROJECT_TEMPLATES = [
    {
        "slug": "da-retail-sales-insights",
        "track": "data-analyst",
        "title": "Retail sales performance analysis",
        "problem_statement": "A small retailer wants to know which products, regions and months drive revenue, and "
                             "where sales are declining, so they can plan next quarter's stock and promotions.",
        "target_skills": ["sql", "data-cleaning", "eda", "data-visualization", "data-storytelling"],
        "dataset_guidance": "Use any public retail or e-commerce transactions dataset with dates, products, "
                            "regions and amounts (for example a sample dataset from a government open-data portal "
                            "or a public dataset repository). Note its source and licence in your README.",
        "milestones": [
            M("Data audit and cleaning", "Load the dataset, document its columns, and clean it.",
              ["Cleaning notebook or SQL script", "Data dictionary"],
              ["Missing values, duplicates and invalid dates are handled and explained",
               "A data dictionary lists every column with type and meaning"],
              ["Check row counts before and after each cleaning step."], ["data-cleaning"], STD_RUBRIC),
            M("Exploratory analysis with SQL", "Answer five business questions with SQL queries.",
              ["SQL file with five queries and their results"],
              ["Uses GROUP BY and at least one JOIN or window function", "Each query answers a stated question"],
              ["Write the question as a comment above each query."], ["sql", "eda"], STD_RUBRIC),
            M("Dashboard", "Build a dashboard of the key metrics.",
              ["Dashboard screenshot or link", "Short description of each chart"],
              ["Shows revenue trend, top products and regional split", "Charts have titles, labels and units"],
              ["Prefer simple bar and line charts over complex visuals."], ["data-visualization"], STD_RUBRIC),
            M("Findings report", "Write a one-page summary with recommendations.",
              ["Report (README section or PDF)"],
              ["States three findings supported by numbers", "Lists limitations of the data"],
              ["Lead with the recommendation, then the evidence."], ["data-storytelling"], STD_RUBRIC),
        ],
    },
    {
        "slug": "da-public-health-trends",
        "track": "data-analyst",
        "title": "Public open-data trend report",
        "problem_statement": "A local organisation needs an evidence-based summary of a public indicator (for "
                             "example air quality, transport use or health statistics) over time and by area.",
        "target_skills": ["pandas", "statistics", "data-visualization", "excel"],
        "dataset_guidance": "Choose an indicator from an official open-data portal in your country. Record the URL, "
                            "licence and download date.",
        "milestones": [
            M("Question and data", "Define three questions and prepare the data with pandas.",
              ["Notebook with loading and preparation"], ["Questions are specific and measurable",
                                                         "Data types and missing values are handled"],
              ["Keep the raw file unchanged; write cleaned data to a new file."], ["pandas"], STD_RUBRIC),
            M("Statistical summary", "Describe trends and compare areas with appropriate statistics.",
              ["Notebook section with summary statistics"],
              ["Uses averages and spread, not only totals", "States whether differences may be due to chance"],
              ["Report medians when data is skewed."], ["statistics"], STD_RUBRIC),
            M("Visual report", "Create charts and a short written report.",
              ["Charts", "Written summary"], ["Each chart supports one stated finding",
                                              "The summary includes limitations"],
              ["Use consistent colours for the same category."], ["data-visualization"], STD_RUBRIC),
        ],
    },
    {
        "slug": "be-task-api",
        "track": "python-backend-developer",
        "title": "Team task management API",
        "problem_statement": "A small team needs a REST API to create projects and tasks, assign them, and track "
                             "status, with authentication so users only see their own team's data.",
        "target_skills": ["fastapi", "rest-apis", "postgresql", "authentication", "authorization", "testing"],
        "dataset_guidance": None,
        "milestones": [
            M("API design and models", "Design resources, endpoints and the database schema.",
              ["API design document", "Database models and migration"],
              ["Endpoints follow REST conventions with correct status codes", "Schema has keys and constraints"],
              ["Draw the entities and relations before coding."], ["rest-apis", "postgresql"], STD_RUBRIC),
            M("CRUD endpoints", "Implement project and task endpoints with validation.",
              ["Repository link", "OpenAPI docs screenshot"],
              ["Input validation returns clear 422 errors", "Pagination on list endpoints"],
              ["Use Pydantic models for request and response bodies."], ["fastapi"], STD_RUBRIC),
            M("Authentication and permissions", "Add login and per-team authorization.",
              ["Auth implementation", "Notes on the security approach"],
              ["Passwords are hashed with a modern algorithm", "Users cannot read other teams' tasks"],
              ["Write a test that tries to access another team's task."], ["authentication", "authorization"],
              STD_RUBRIC),
            M("Tests and deployment notes", "Add automated tests and a README with run instructions.",
              ["Test suite", "README"], ["At least ten meaningful tests pass", "README explains setup and env vars"],
              ["Use a separate test database."], ["testing"], STD_RUBRIC),
        ],
    },
    {
        "slug": "be-url-shortener",
        "track": "python-backend-developer",
        "title": "URL shortener with analytics",
        "problem_statement": "Build a URL shortening service that records click analytics and protects against "
                             "abuse.",
        "target_skills": ["fastapi", "sql", "error-handling", "docker", "api-documentation"],
        "dataset_guidance": None,
        "milestones": [
            M("Core service", "Create and resolve short links.",
              ["Repository link"], ["Short codes are unique and collision-safe", "Unknown codes return 404"],
              ["Validate submitted URLs before storing them."], ["fastapi", "error-handling"], STD_RUBRIC),
            M("Analytics", "Record clicks and expose a statistics endpoint.",
              ["Statistics endpoint", "SQL used for aggregation"],
              ["Counts clicks per day per link", "Does not store full IP addresses"],
              ["Aggregate in SQL rather than in Python loops."], ["sql"], STD_RUBRIC),
            M("Packaging and docs", "Containerise the service and document the API.",
              ["Dockerfile", "API documentation"], ["Runs with one documented command", "Every endpoint documented"],
              ["Use a slim base image and a non-root user."], ["docker", "api-documentation"], STD_RUBRIC),
        ],
    },
    {
        "slug": "ml-churn-prediction",
        "track": "junior-ml-engineer",
        "title": "Customer churn prediction pipeline",
        "problem_statement": "A subscription business wants to identify customers likely to cancel so the "
                             "retention team can contact them, and needs to understand which factors matter.",
        "target_skills": ["data-preprocessing", "feature-engineering", "classification", "model-evaluation",
                          "ml-pipelines", "model-explainability"],
        "dataset_guidance": "Use a public customer churn dataset with a clear licence, or generate a synthetic "
                            "dataset and document how.",
        "milestones": [
            M("Problem framing and baseline", "Define the target, metric and a simple baseline.",
              ["Notebook with framing and baseline"],
              ["Explains why the chosen metric fits an imbalanced problem", "Baseline score reported on a test set"],
              ["Split data before any preprocessing."], ["classification", "model-evaluation"], STD_RUBRIC),
            M("Pipeline and features", "Build a scikit-learn Pipeline with preprocessing and features.",
              ["Pipeline code"], ["No data leakage between train and test", "Cross-validation used for selection"],
              ["Put scaling and encoding inside the Pipeline."], ["ml-pipelines", "feature-engineering"],
              STD_RUBRIC),
            M("Evaluation and explanation", "Compare models and explain predictions.",
              ["Evaluation report"], ["Reports precision, recall and a confusion matrix",
                                      "Explains the top factors with a valid method"],
              ["Choose a decision threshold based on business cost."], ["model-explainability"], STD_RUBRIC),
        ],
    },
    {
        "slug": "ml-model-service",
        "track": "junior-ml-engineer",
        "title": "Model serving API with monitoring",
        "problem_statement": "Serve a trained model behind an API with input validation, versioning and basic "
                             "monitoring of prediction inputs.",
        "target_skills": ["model-serving", "ml-deployment", "model-monitoring", "fastapi", "docker"],
        "dataset_guidance": "Reuse a model you trained earlier or train a small model on a public dataset.",
        "milestones": [
            M("Serving endpoint", "Expose the model with a validated prediction endpoint.",
              ["Repository link"], ["Invalid inputs return clear errors", "Model version included in responses"],
              ["Load the model once at startup."], ["model-serving", "fastapi"], STD_RUBRIC),
            M("Packaging", "Containerise and document the service.",
              ["Dockerfile", "README"], ["Image builds and runs with documented commands",
                                         "Model artefact is versioned"],
              ["Pin dependency versions."], ["ml-deployment", "docker"], STD_RUBRIC),
            M("Monitoring", "Log prediction inputs and detect drift on one feature.",
              ["Monitoring script or endpoint"], ["Compares live input distribution with training data",
                                                  "Explains what action a drift alert triggers"],
              ["Start with simple summary statistics before advanced tests."], ["model-monitoring"], STD_RUBRIC),
        ],
    },
]
