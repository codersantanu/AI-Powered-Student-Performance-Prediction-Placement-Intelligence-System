# StudentIQ implementation status

## Project audit

The Git history shows the app was built incrementally: the React workspace, Flask authentication and data APIs, role-specific endpoints, reports, and assessment workflows were added before the latest MySQL-specific setup changes. The existing UI, services, SQLAlchemy models, migrations, and routes are retained; this update does not rebuild the architecture.

The current local development path uses SQLite through Flask-SQLAlchemy and Flask-Migrate. `scripts/start_dev.sh` explicitly selects SQLite and local cookie settings; PostgreSQL remains configurable using `psycopg`. Local secrets, database files, CSVs, and model artifacts are ignored by Git.

## Machine-learning contract

The local candidate dataset is a placement dataset: the verified target is `placed` (`0` = Not Placed, `1` = Placed), not next-semester pass/fail. Its 13 base columns and the four engineered features defined in the accompanying notebook match the serialized feature names found in the candidate local model. The adapter now creates the exact ordered model frame, validates its feature contract/classes/target, supports direct estimator or metadata-wrapped joblib artifacts, stores predictions, and only returns class probabilities when `predict_proba` exists.

The candidate model and dataset were not copied into the repository. After explicit trust authorization, the local `RandomForestClassifier` was loaded and runtime-checked against all 17 ordered features and the `placed` target; inference succeeded using synthetic smoke-test inputs without saving a prediction. `MODEL_PATH` is set only in the ignored private `backend/.env`. The model supports probabilities, but is not marked calibrated and contains no genuine evaluation metrics, so the UI does not claim either. Training remains optional; the training script supports student-grouped three-way splits when `student_id` exists and checks for overlap.

## Existing application functionality

- React student/admin workspaces, profile editing, academic records, reports, and authenticated API services remain in place.
- The Flask application factory defaults to an ignored SQLite database; API health also checks database connectivity.
- Local cookie authentication and CSRF protection are configurable for HTTP development and production HTTPS.
- Student registration remains student-only; admin creation is a CLI operation.
- Generic SQLAlchemy assessment endpoints remain available and continue to protect answer keys.
- The technical, behavioural, and psychometric banks now use portable SQLAlchemy tables created by Alembic revision `9c4a17d2e6f1`. The SQLite setup applies the migration and runs `flask import-assessment-banks`; the importer reads literal INSERT rows from the preserved source SQL without executing its MySQL-specific or destructive statements.
- The existing local `instance/studentiq_local.db` is migrated to revision `9c4a17d2e6f1` and contains the three imported banks. Re-running the importer leaves existing bank content and attempts unchanged.
- Original technical scoring and answer keys, behavioural interpretations and option-to-dimension mappings, and psychometric question/option interpretations are retained. The source provides no psychometric scoring mappings, so those results are explicitly reflection-only and contain no fabricated dimension scores.
- Students can attempt only published banks. The server validates choices, scores technical and mapped behavioural submissions, persists results and response history, and never returns answer keys. Students see their own dashboard/history/report results; administrators can publish or unpublish banks and review per-student results.
- To roll back the assessment migration, back up the SQLite database first, then run `DATABASE_URL=sqlite:///studentiq_local.db .venv/bin/flask --app backend.app db downgrade 53dc7fa208d7`. This removes the imported assessment banks and all associated attempts/results. Restore the backup to recover data; re-importing the preserved source SQL restores bank content but not student attempts.

## Validation status

Backend assessment workflow tests cover the SQLite importer, idempotency, role checks, answer-key privacy, technical negative marking, behavioural scoring, reflection-only psychometric submissions, ownership, history, dashboard/report integration, and admin publishing. The migration has been tested through SQLite upgrade, downgrade, and re-upgrade on a temporary database. Run the project test commands in README.md for the latest full-suite status. MySQL integration tests remain optional and require a separately isolated MySQL test database.
