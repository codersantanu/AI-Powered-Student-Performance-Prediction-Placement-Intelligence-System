# StudentIQ

StudentIQ is a React/TypeScript student workspace backed by a Flask API, SQLAlchemy, SQLite for local development, and optional scikit-learn placement predictions.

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

Optional retraining is explicit and uses only a user-provided CSV with the above columns and verified `placed` labels:

```bash
.venv/bin/python -m backend.train_model /path/to/student_marks_dataset-v3.csv \
  /path/to/private/studentiq-placement.joblib
```

When `student_id` is present, training, validation, and test partitions are split by student group and checked for overlap. Without it, the script uses stratified row splits and records that no student-level grouping was possible. Training is not run automatically.

## Application workflows

The existing application includes student registration/login, profile and academic records, role-protected admin endpoints, student-specific dashboards and history, reports/PDF downloads, recommendations based on saved academic information, and assessment APIs. Protected records are scoped to the signed-in account; assessment answer keys remain server-side.

SQLite is the default local database. PostgreSQL URLs are supported when configured with the `psycopg` driver. The existing MySQL SQL scripts are retained for legacy compatibility and are not run by the SQLite setup.

### Imported assessment banks

The technical, behavioural, and psychometric assessment pages use portable SQLAlchemy tables in SQLite (and PostgreSQL). The Ubuntu setup applies their Alembic migration and imports the original question-bank INSERT data. To run these steps separately:

```bash
DATABASE_URL=sqlite:///studentiq_local.db .venv/bin/flask --app backend.app db upgrade
DATABASE_URL=sqlite:///studentiq_local.db .venv/bin/flask --app backend.app import-assessment-banks
```

The import command is idempotent and does not execute the archived MySQL scripts; it parses only their literal assessment INSERT rows. The original destructive SQL files remain untouched. Imported banks contain 20 technical questions, 15 behavioural questions, and 15 psychometric questions. Technical answer keys and scoring rules, behavioural option interpretations and 140 dimension mappings, and psychometric option interpretations are retained. The archived psychometric source has no option-to-dimension scoring mappings, so the app stores those responses for reflection and does not invent dimension scores.

An administrator signs in and publishes the imported suites from **Assessment Publishing**. Students see only published assessments. Scores are computed on the server; question keys and technical explanations are not returned to student clients. Submitted results are included in student dashboards, assessment history, and relevant reports.

To roll back the assessment schema, first stop the app and back up the SQLite database. Downgrading removes the assessment banks, attempts, responses, and results; restore the backup to recover them:

```bash
cp instance/studentiq_local.db instance/studentiq_local.db.before-assessment-rollback
DATABASE_URL=sqlite:///studentiq_local.db .venv/bin/flask --app backend.app db downgrade 53dc7fa208d7
```

To reinstall, run the SQLite `flask db upgrade` and `flask import-assessment-banks` commands above again. The original source question banks are required for importing.

## Tests

```bash
.venv/bin/python -m pytest backend/tests -q
npx tsc --noEmit
npm run build
npx playwright install chromium   # one-time, if Chromium is not installed
npx playwright test
```

MySQL integration tests are optional and require a separately provisioned isolated test database. Do not point them at a personal or production database.

## Privacy and production

`.env` files, local SQLite databases, CSV datasets, and pickle/joblib artifacts are excluded from Git. Never commit student records, model files, credentials, or real data. Before production, use HTTPS with secure cookies, a strong secret, a managed PostgreSQL database, backups, and a reviewed model/data provenance process.
