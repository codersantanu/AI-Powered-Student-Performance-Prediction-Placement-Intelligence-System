# StudentIQ

StudentIQ is a React/TypeScript student workspace backed by a Flask API, SQLAlchemy, SQLite for local development, and an existing scikit-learn placement model. It includes student and admin workspaces, academic records, technical/behavioural/psychometric assessment workflows, prediction history, recommendations, and downloadable reports.

## Ubuntu/Linux quick start

Requirements:

- Python 3.11–3.14 (Python 3.12 recommended; scikit-learn is pinned for the supplied artifact)
- Node.js 20.19+ or 22.12+, npm
- Python `venv` support

From the project root:

```bash
bash scripts/setup_ubuntu.sh
bash scripts/start_dev.sh
```

Open `http://127.0.0.1:5173`. The Flask API is at `http://127.0.0.1:5000/api`, and its health endpoint is `http://127.0.0.1:5000/api/health`. The setup script preserves an existing private `backend/.env`; it creates one with a fresh local key only when absent.

To run the services separately:

```bash
DATABASE_URL=sqlite:///studentiq_local.db JWT_AUTH_MODE=cookie JWT_COOKIE_SECURE=false \
  .venv/bin/python -m backend.app
```

```bash
VITE_API_URL=http://127.0.0.1:5000/api VITE_AUTH_MODE=cookie \
  npm run dev -- --host 127.0.0.1
```

The SQLite database is stored at `instance/studentiq_local.db` and is ignored by Git. Any older `instance/studentiq.db` is left untouched. Schema changes are applied with migrations:

```bash
DATABASE_URL=sqlite:///studentiq_local.db JWT_AUTH_MODE=cookie JWT_COOKIE_SECURE=false \
  .venv/bin/flask --app backend.app db upgrade
```

### Environment and authentication

Copy `backend/.env.example` to `backend/.env` if needed. Set `JWT_SECRET_KEY` to a random secret of at least 32 characters (for example, generate one with `python -c "import secrets; print(secrets.token_hex(48))"`). The Flask app loads this file. Local development uses:

```text
DATABASE_URL=sqlite:///studentiq_local.db
JWT_AUTH_MODE=cookie
JWT_COOKIE_SECURE=false
```

Keep `VITE_AUTH_MODE` in the frontend environment aligned with `JWT_AUTH_MODE`. Cookie auth uses HttpOnly cookies and CSRF protection. Set `JWT_COOKIE_SECURE=true` only when serving over HTTPS. Bearer mode remains available for clients that explicitly need it.

### Administrator account

Create an administrator from a trusted terminal; public registration creates student accounts only:

```bash
DATABASE_URL=sqlite:///studentiq_local.db JWT_AUTH_MODE=cookie JWT_COOKIE_SECURE=false \
  .venv/bin/flask --app backend.app create-admin
```

Use the interactive prompts and a unique password of at least 12 characters.

## Machine-learning model and dataset

The local dataset candidate `student_marks_dataset-v3.csv` has 15,000 rows, 13 numeric academic input columns, and the verified binary target `placed` (`0` = Not Placed, `1` = Placed). The inspected file has no missing cells and no `student_id` column. Its rows were not printed or copied into this repository.

The corresponding notebook documents these four engineered features, in addition to the 13 raw inputs:

- `cgpa_std`: sample standard deviation of `sem1` through `sem8`
- `academic_slope`: linear trend across semesters 1–8
- `schooling_avg`: mean of `class10marks` and `class12marks`
- `tech_to_behavioral_ratio`: `techtest / (behavioraltest + 1e-5)`

The trusted local model is configured in the private `backend/.env`; its file remains outside Git. Pickle/joblib files can execute code when loaded, so only point `MODEL_PATH` at an artifact you trust. The configured estimator was runtime-checked against the exact feature contract and produced an inference for a synthetic smoke-test input:

```text
MODEL_PATH=/home/your-user/Downloads/model(1).pkl
```

The adapter verifies the estimator's exact 17-feature order, binary classes, and `placed` target before enabling predictions. The connected `RandomForestClassifier` supports class probabilities, but they are uncalibrated; raw model files do not provide verified evaluation metrics, so the UI shows no metrics. The discovered dataset, notebook, and model remain outside Git.

The ordered estimator input contract is:

1. Raw features: `class10marks`, `class12marks`, `sem1`, `sem2`, `sem3`, `sem4`, `sem5`, `sem6`, `sem7`, `sem8`, `techtest`, `behavioraltest`, `psycotest`.
2. Engineered features: `cgpa_std`, `academic_slope`, `schooling_avg`, `tech_to_behavioral_ratio`.

The API validates all 13 raw values, then calculates the four engineered values in this order. The target is binary `placed` (`0` = Not Placed, `1` = Placed); the output is a model estimate, not a guaranteed employment outcome. Probabilities are shown only when supported by the loaded estimator and remain uncalibrated.

Optional retraining is explicit and uses only a user-provided CSV with the above columns and verified `placed` labels:

```bash
.venv/bin/python -m backend.train_model /path/to/student_marks_dataset-v3.csv \
  /path/to/private/studentiq-placement.joblib
```

When `student_id` is present, training, validation, and test partitions are split by student group and checked for overlap. Without it, the script uses stratified row splits and records that no student-level grouping was possible. Training is not run automatically.

## Application workflows

The existing application includes student registration/login, profile and academic records, role-protected admin endpoints, student-specific dashboards and history, reports/PDF downloads, recommendations based on saved academic information, and assessment workflows. Protected records are scoped to the signed-in account; assessment answer keys remain server-side.

SQLite is the default and tested local database. PostgreSQL URLs can be configured with the `psycopg` driver, but a live PostgreSQL deployment is not part of this release-candidate verification. Optional MySQL compatibility is tested only against a separately provisioned `_test` database. The legacy MySQL SQL files are retained as source material for importing the assessment content; they are not executed by the application setup.

### Imported assessment banks

The technical, behavioural, and psychometric assessment pages use portable SQLAlchemy tables. SQLite is verified locally; PostgreSQL is configurable but was not live-tested in this audit. The Ubuntu setup applies the Alembic migration and imports the original question-bank INSERT data. To run these steps separately:

```bash
DATABASE_URL=sqlite:///studentiq_local.db .venv/bin/flask --app backend.app db upgrade
DATABASE_URL=sqlite:///studentiq_local.db .venv/bin/flask --app backend.app import-assessment-banks
```

The import command is idempotent and does not execute the archived MySQL scripts; it parses only their literal assessment INSERT rows. The retained SQL files are legacy source material and are not used to create or alter the current application schema. Imported banks contain 20 technical questions, 15 behavioural questions, and 15 psychometric questions. Technical answer keys and scoring rules, behavioural option interpretations and 140 dimension mappings, and psychometric option interpretations are retained. The archived psychometric source has no option-to-dimension scoring mappings, so the app stores those responses for reflection and does not invent dimension scores.

An administrator signs in and publishes the imported suites from **Assessment Management**. The same page provides CRUD for the separate generic question bank; the original imported suites remain preserved and are managed through publishing controls, not individual question editing. Students see only published suites. Scores are computed on the server; question keys and technical explanations are not returned to student clients. Submitted results are included in student dashboards, assessment history, and relevant reports.

To roll back the assessment schema, first stop the app and back up the SQLite database. Downgrading removes the assessment banks, attempts, responses, and results; restore the backup to recover them:

```bash
cp instance/studentiq_local.db instance/studentiq_local.db.before-assessment-rollback
DATABASE_URL=sqlite:///studentiq_local.db .venv/bin/flask --app backend.app db downgrade 53dc7fa208d7
```

To reinstall, run the SQLite `flask db upgrade` and `flask import-assessment-banks` commands above again. The original source question banks are required for importing.

## API overview

The Flask API is rooted at `/api`; protected endpoints require the configured cookie or bearer authentication mode. Main route groups:

| Workflow | Routes |
|---|---|
| Health | `GET /health` |
| Authentication | `POST /auth/register`, `POST /auth/login`, `GET /auth/session`, `POST /auth/session`, `GET /auth/me`, `POST /auth/logout` |
| Student workspace | `GET, PUT /student/profile`; `GET, POST /student/profile/photo`; `GET /student/academic-records`, `/student/dashboard`, `/student/semesters`; `GET, POST /student/study-sessions`, `/student/skills`, `/student/goals`; `PUT, DELETE /student/study-sessions/<id>`, `/student/skills/<id>`, `/student/goals/<id>` |
| Generic assessments | `GET /assessments`, `POST /assessments/start`, `POST /assessments/submit`, `GET /assessments/results` |
| Imported suites | `GET /special-assessments/<kind>`, `POST /special-assessments/<kind>/start`, `POST /special-assessments/<kind>/submit`, `GET /special-assessments/<kind>/results` (`kind` is `technical`, `behavioural`, or `psychometric`) |
| Predictions | `POST /predictions/generate`, `GET /predictions/history`, `GET /predictions/model-metrics` |
| Reports | `GET /student/reports`, `/student/reports/history`, `/student/reports/<key>`, `/student/reports/<key>/download`, `/admin/reports/download` |
| Administrator | `GET /admin/dashboard`, `/admin/predictions`, `/admin/special-assessments`; `GET, POST /admin/students`, `/admin/academic-records`, `/admin/assessments`, `/admin/questions`; `GET, PUT /admin/students/<id>`; `PUT, DELETE /admin/academic-records/<id>`, `/admin/questions/<id>`; `GET /admin/special-assessments/<kind>/<student_profile_id>/results`; `PUT /admin/special-assessments/<kind>/<id>/publish` |

The full route map is available with `.venv/bin/flask --app backend.app routes`.

## Tests

Most recent local verification for this release audit: backend **30 passed, 1 skipped** (the opt-in MySQL integration test; no isolated MySQL URL was configured); TypeScript passed; production Vite build passed; Playwright **4 passed**. SQLite migration upgrade, rollback to `53dc7fa208d7`, re-upgrade, `integrity_check`, and `foreign_key_check` passed on a temporary database. The live PostgreSQL/MySQL services were not tested as part of this run.

```bash
.venv/bin/python -m pytest backend/tests -q
npx tsc --noEmit
npm run build
npx playwright install chromium   # one-time, if Chromium is not installed
VITE_TEST_PORT=5174 TEST_URL=http://localhost:5174 npx playwright test
```

The Playwright suite uses sample-preview data and mocked auth for UI coverage; API and persistence behavior is verified separately by backend tests. The optional MySQL integration test requires a separately provisioned, migrated `_test` database and imported banks; see [database/mysql/README.md](./database/mysql/README.md). Never point it at a personal or production database.

## Privacy and production

`.env` files, local SQLite databases, CSV datasets, and pickle/joblib artifacts are excluded from Git. Never commit student records, model files, credentials, or real data. Cookie mode keeps the access JWT in an HttpOnly cookie and uses CSRF protection; bearer mode returns a token to the client and should be used only when needed. Local HTTP uses `JWT_COOKIE_SECURE=false`; HTTPS deployments must set it to `true`.

This repository is a local release candidate, not a production deployment. Before production, configure HTTPS and secure cookies, a strong secret, a managed and verified database with backups, rate-limiting and operational monitoring, and a reviewed model/data provenance process. The model's probabilities are uncalibrated, no genuine evaluation metrics are available, and PostgreSQL has not received a live integration test in this audit.
