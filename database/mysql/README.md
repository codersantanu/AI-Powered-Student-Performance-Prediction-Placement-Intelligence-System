# Legacy MySQL assessment SQL

The SQL files in this directory are retained as source material for the original assessment-bank content and as input to the `flask import-assessment-banks` command. The importer parses the literal assessment rows; it does not execute these SQL files.

The supported local setup is SQLite. PostgreSQL may be configured through `DATABASE_URL` with the `psycopg` driver. The current assessment schema is created by Alembic revision `9c4a17d2e6f1` and uses the portable `special_assessment_*` tables. Do not use the legacy SQL files to create the current schema or point the current application at a legacy MySQL schema.

For the normal SQLite setup, run the Ubuntu setup script from the repository root:

```bash
bash scripts/setup_ubuntu.sh
```

To apply migrations and import the preserved assessment content manually:

```bash
DATABASE_URL=sqlite:///studentiq_local.db \
  .venv/bin/flask --app backend.app db upgrade
DATABASE_URL=sqlite:///studentiq_local.db \
  .venv/bin/flask --app backend.app import-assessment-banks
```

The psychometric source has no option-to-dimension score mappings. The application preserves those questions and supports reflection-only results; do not invent mappings to enable numeric scores.

## Optional MySQL compatibility test

The backend includes an opt-in MySQL integration test for the current migrated schema. It does not create, migrate, or drop schemas. Prepare a dedicated database whose name ends in `_test`, apply the current migration, and import the banks before running it:

```bash
export STUDENTIQ_MYSQL_TEST_URL='mysql+pymysql://user:password@127.0.0.1/studentiq_app_test?charset=utf8mb4'
export DATABASE_URL="$STUDENTIQ_MYSQL_TEST_URL"
export JWT_SECRET_KEY='local-test-secret-at-least-32-characters-long'
.venv/bin/flask --app backend.app db upgrade
.venv/bin/flask --app backend.app import-assessment-banks
.venv/bin/python -m pytest backend/tests/test_mysql_integration.py -q
```

The test checks the current Alembic revision and imported technical bank, then creates uniquely named test accounts and an assessment attempt. It restores the bank's original published state but leaves test accounts and results in the `_test` database. Never use a personal, application, or production database URL.

The older `tech_*`, `beh_*`, and `psy_*` database layouts and their foreign keys are not the current ORM schema. Do not execute the legacy SQL scripts against an existing application database. Keep any legacy database unchanged unless a separate, reviewed migration has been approved.
