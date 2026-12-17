# M08 — Deployment and Submission

## 1. What was built

- A multi-stage `Dockerfile`: the frontend build is served as static files by the API image, with Tesseract installed.
- `docker-compose.yml` with Postgres, API (which runs migrations) and worker.
- `.dockerignore`, `.env.example`, and a README with local setup, seed, verification scripts and Docker instructions.
- Operator scripts: `scripts/seed_demo.py`, `scripts/import_fixtures.py`, `scripts/reprocess_documents.py`, `scripts/smoke_test.py`.

## 2. Why it was required

The brief asks for a public repository, a live demo and run instructions.

## 3. How it works (simple)

`docker compose up --build` starts Postgres, the API (applying Alembic migrations first) and the worker. The API serves the built React app. Secrets come from `.env`, which is never committed.

## 4. Technologies used

Docker, Docker Compose, Alembic, Uvicorn.

## 5. Important terminology

**ENV:** `development`/`test` enable dev conveniences (insecure cookie flag, failure injection for signed-in users). Any other value is treated as production and requires a real `SESSION_SECRET`.

## 6. Files and modules involved

`Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.env.example`, `.gitignore`, `README.md`, `backend/alembic.ini`, `backend/migrations/`, `scripts/*.py`.

## 7. Important functions and classes

`app/main.py` mounts the static SPA when it is present; `Settings` validates production configuration.

## 8. Execution flow

`docker compose up --build`:

1. The `db` container must pass its health check before anything else starts.
2. The `api` container runs `alembic upgrade head`, then starts `uvicorn`.
3. The `worker` container starts `python -m app.workers.runner`.
4. Then seed the demo data and import fixtures, following the README.

## 9. Relevant algorithms

None.

## 10. Database interactions

Alembic migration `001_initial_schema.py`.

## 11. API interactions

Health: `GET /api/health`. Operator metrics: `GET /api/metrics` with `X-Metrics-Token` in production.

## 12. Security considerations

- Compose refuses to start without `SESSION_SECRET`.
- `.dockerignore` keeps `.env`, venvs, storage and fixtures out of images.
- The assignment PDF, fixture ZIP and fixtures are gitignored because redistribution permission is unclear; the README gives import instructions instead.
- The demo password comes from `DEMO_PASSWORD` or is generated per seed.

## 13. Alternatives considered

Render, Fly.io or Railway for hosting; separate frontend hosting on a CDN.

## 14. Why the implemented approach was selected

One image for API and SPA (plus the worker command) is the simplest artifact to deploy on any container host with a managed Postgres.

## 15. Tests executed and observed results

- Local (non-Docker) stack verified: API health 200, the worker processes jobs, the UI on :5173 returns 200, pytest passes 29/29 and the smoke test 53/53.
- Config guard verified: `ENV=production` with a short secret fails at startup, and a 40-character secret starts normally.
- **Docker build not executed:** Docker is not installed on this machine. **Public deployment not performed:** it needs the candidate's hosting account. No deployment URL is claimed.

## 16. Bugs encountered and actual fixes

- Compose used `APP_ENV`, but the app reads `ENV`, so compose deployments silently ran in development mode. Fixed.
- No `.dockerignore`, so a build would have copied the Windows virtualenv and the local `.env` into the image. Added one.

## 17. Limitations

- The Docker image is unverified.
- Local file storage needs a persistent volume (compose defines `pd_storage`); production should use object storage.
- The repository is local only (branch `main`, initialised 2026-12-17); there is no remote yet. Before committing, the staged files were scanned for key and password patterns (no matches) and checked to exclude `.env`, storage, fixtures and the assignment materials.

## 18. Likely interview questions

**How do migrations run in production?**
The API container runs `alembic upgrade head` before starting Uvicorn. With several replicas, this should move to a one-off release job to avoid concurrent migrations.

**What must an operator set?**
`SESSION_SECRET` (32+ random characters), `DATABASE_URL`, `STORAGE_DIR` on a persistent volume, `CORS_ORIGINS`, and optionally `METRICS_TOKEN`, `FAIL_INJECT_TOKEN` (only for test environments) and `OPENAI_API_KEY`.
