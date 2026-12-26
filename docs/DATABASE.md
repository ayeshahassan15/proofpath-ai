# Database

PostgreSQL 16+ through SQLAlchemy 2 and Alembic (`backend/alembic/versions/`). The schema is created by a single
initial migration (`0001_initial_schema.py`). It enables `pgvector` when the extension is available and otherwise
stores embeddings as JSON. The models are in `backend/app/models/`.

```bash
cd backend
alembic upgrade head        # create or upgrade the schema
python -m app.cli seed      # reference data: tracks, skills, prerequisites, challenges, resources, job descriptions
```

## Tables by area

| Area (module) | Tables |
|---|---|
| Users (`user.py`) | users, user_profiles, user_preferences, user_sessions, auth_tokens, roles, user_roles, profile_items, user_documents |
| Career taxonomy (`career.py`) | career_tracks, occupations, skill_categories, skills, skill_prerequisites, career_required_skills, job_descriptions |
| Evidence (`evidence.py`) | user_skills, skill_evidence, github_connections, github_repositories, portfolio_projects, project_milestones, project_submissions |
| Assessment (`assessment.py`) | challenge_templates, challenges, challenge_rubrics, challenge_test_cases, assessment_attempts, assessment_submissions, assessment_results, assessment_feedback |
| Learning (`learning.py`) | learning_resources, learning_paths, learning_milestones, learning_progress, recommendations |
| AI (`ai.py`) | agent_workflows, agent_checkpoints, agent_checkpoint_writes, llm_providers, llm_usage_logs, model_evaluations, prompt_versions, retrieval_documents, document_chunks |
| System (`system.py`) | career_passports, share_links, exported_reports, audit_logs, background_jobs, notifications, application_settings, activity_events |

## Conventions

- UUID primary keys; `created_at` / `updated_at` timestamps with time zone (UTC).
- User-owned rows have a `user_id` foreign key. Services check ownership on every read and write; deleting a user
  cascades to their data.
- Soft delete (`deleted_at`) on evidence, portfolio projects, learning paths, profile items and documents, so history
  survives everyday edits. Account deletion is a hard delete: the user row is removed and their data cascades with it.
- Secrets are never stored in plain text: session and share-link tokens, reset tokens and e-mail codes are stored as hashes;
  GitHub tokens are encrypted with Fernet.
- `skill_evidence` is append-only by design: a skill's status is always recomputed from its evidence rows.
- `challenges.hidden` holds reference answers, hidden tests and expected SQL rows. The API never returns it to learners.
- `background_jobs` is the worker queue (claimed with `FOR UPDATE SKIP LOCKED`, retried with backoff).
- `agent_checkpoints` / `agent_checkpoint_writes` store LangGraph state so workflows can pause for human approval and
  resume.

## Tests

Tests use a separate database (`TEST_DATABASE_URL`, default `postgresql+psycopg://postgres@localhost:5432/proofpath_test`).
