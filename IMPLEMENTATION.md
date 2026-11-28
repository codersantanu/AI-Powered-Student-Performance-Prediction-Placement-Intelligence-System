# StudentIQ implementation and release-audit status

## Architecture

- Frontend: React, TypeScript, Vite, Tailwind CSS, React Router, Recharts, and Axios.
- Backend: Flask, Flask-SQLAlchemy, Flask-Migrate, Flask-JWT-Extended, scikit-learn, and ReportLab.
- Local database: SQLite. PostgreSQL can be configured through SQLAlchemy and `psycopg`, but a live PostgreSQL database was not tested in this audit.
- Authentication: student-only public registration, CLI-created administrators, role-protected admin endpoints, 30-minute JWTs, and selectable cookie or bearer mode. Cookie mode uses HttpOnly cookies and CSRF protection; it no longer returns the access JWT in JSON.
- API route groups cover health, authentication, student profiles/records, generic assessments, imported assessment suites, predictions/history, reports, and admin management. See the route table in README.md or run `flask --app backend.app routes`.

The project was built incrementally. This audit kept the existing architecture and ML integration, corrected specific validation/authentication issues, added the missing generic question-bank UI, and synchronized outdated documentation.

## Student and administrator workflows

- Students can register, log in, update profiles, read their own academic records, track study sessions/skills/goals, attempt published assessments, view their assessment and prediction history, receive record-based recommendations, and access reports.
- Admins can manage students and academic records, view dashboards/reports, publish imported assessment suites, and create/edit/delete generic question-bank entries from **Assessment Management**.
- The generic question bank is separate from the imported technical, behavioural, and psychometric suites. The source suites are preserved and can be published/unpublished; their individual imported questions are not editable in the admin UI.
- Student routes and test coverage enforce account ownership. Question answer keys/explanations are omitted from student assessment payloads; the scoring is server-side.
- Psychometric source questions are retained, but the source has no option-to-dimension score mappings. Results remain reflection-only; no dimension scores are fabricated.

## Database and migrations

- SQLite is the local default, and the migration path is Alembic revision `53dc7fa208d7` followed by `9c4a17d2e6f1`.
- The second migration adds portable `special_assessment_*` tables for imported banks, attempts, responses, and results.
- `flask import-assessment-banks` parses source INSERT rows idempotently; it does not execute the legacy MySQL SQL scripts.
- A temporary SQLite database passed migration upgrade, rollback to `53dc7fa208d7`, re-upgrade, `PRAGMA integrity_check`, and `PRAGMA foreign_key_check`.
- The optional MySQL integration test now checks the current migrated schema and technical-bank workflow. It was skipped because no isolated MySQL `_test` database URL was configured. No live PostgreSQL verification was performed.

## Machine-learning contract

The connected local artifact was runtime-checked as a `RandomForestClassifier` for target `placed` (`0` = Not Placed, `1` = Placed). It accepts these 17 ordered features:

1. `class10marks`
2. `class12marks`
3. `sem1`
4. `sem2`
5. `sem3`
6. `sem4`
7. `sem5`
8. `sem6`
9. `sem7`
10. `sem8`
11. `techtest`
12. `behavioraltest`
13. `psycotest`
14. `cgpa_std`
15. `academic_slope`
16. `schooling_avg`
17. `tech_to_behavioral_ratio`

The backend validates the 13 raw values, derives the final four features, checks feature names/order and target classes, and stores successful predictions. The model supports probabilities, but they are uncalibrated. No genuine evaluation metrics are available, and none are displayed. The private model and dataset were not added to Git; retraining remains optional and is not part of setup.

When a training CSV includes `student_id`, the training code uses group-based train/validation/test splits and verifies group separation. Without IDs, it uses stratified row splits and records that student-level grouping was unavailable.

## Audit fixes

- Cookie authentication previously exposed the access JWT in the JSON response while also setting an HttpOnly cookie. Cookie mode now returns user/CSRF data only; bearer mode still returns its access token.
- Integer validation now rejects fractional numeric values instead of silently truncating them.
- Generic assessment starts now reject assessments whose due date has passed.
- Admin question creation now validates the text field and its maximum length.
- PDF report text is escaped before it is parsed by ReportLab, so malformed user-provided markup cannot break report generation.
- The admin assessment page now exposes the existing generic question CRUD APIs and clearly distinguishes that bank from the preserved imported suites.
- The stale MySQL guide and optional integration test were updated to describe the current migration/import workflow rather than the retired schema.

## Verification results

Latest local checks:

- Backend: **30 passed, 1 skipped**. The skipped test is the opt-in MySQL integration test.
- TypeScript: `npx tsc --noEmit` passed.
- Production frontend build: `npm run build` passed.
- Playwright: **4 passed**. It covers sample-preview routes/responsiveness, mocked authentication, and mocked generic question CRUD. It is not a full browser-to-live-Flask end-to-end run.
- SQLite migration upgrade/downgrade/re-upgrade and integrity/foreign-key checks: passed on a temporary database.
- The backend test suite exercises auth/roles, account isolation, academic records, assessments/scoring/privacy, prediction input/feature handling/history, and report/PDF endpoints with isolated SQLite data.

## Remaining release limitations

- The optional MySQL test and any live PostgreSQL deployment were not run in this audit.
- Browser tests use preview/sample data and mocked API calls; end-to-end browser workflows against a running Flask server and the private local model were not executed as one integrated session.
- The model has uncalibrated probabilities and no verified evaluation metrics.
- The imported source question sets are not individually editable in the admin UI; only the separate generic question bank has question CRUD.
- This is a local release candidate, not a production-ready deployment. Production still requires deployment-specific HTTPS/secure-cookie configuration, a managed database and backup plan, model/data provenance review, and operational security controls/monitoring.

See README.md for Ubuntu setup, environment variables, route overview, migrations, and commands.
