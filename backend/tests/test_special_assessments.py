import pytest
from pathlib import Path

from backend import create_app
from backend.assessment_bank_seed import seed_assessment_banks
from backend.extensions import db
from backend.models import User
from backend.special_assessments import normalise_dimension_scores


TEST_SECRET = "sqlite-assessment-test-secret-key-at-least-32-characters"
TEST_PASSWORD = "AssessmentTestPassword123!"


@pytest.fixture()
def sqlite_assessment_app():
    app = create_app({
        "TESTING": True,
        "JWT_AUTH_MODE": "bearer",
        "SQLALCHEMY_DATABASE_URI": "sqlite://",
        "JWT_SECRET_KEY": TEST_SECRET,
    })
    with app.app_context():
        db.create_all()
        seed_assessment_banks(db.session)
        db.session.commit()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def sqlite_assessment_client(sqlite_assessment_app):
    return sqlite_assessment_app.test_client()


def _register(client, email):
    response = client.post(
        "/api/auth/register",
        json={"name": "Assessment Test Student", "email": email, "password": TEST_PASSWORD},
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()["user"]["id"]


def _login(client, email):
    response = client.post(
        "/api/auth/login",
        json={"email": email, "password": TEST_PASSWORD},
    )
    assert response.status_code == 200, response.get_json()
    return {"Authorization": f"Bearer {response.get_json()['access_token']}"}


def _create_admin(app, client):
    with app.app_context():
        user = User(name="Assessment Test Admin", email="assessment-admin@example.test", role="admin")
        user.set_password(TEST_PASSWORD)
        db.session.add(user)
        db.session.commit()
    return _login(client, "assessment-admin@example.test")


def _publish(client, headers, kind, published=True):
    assessment_id = _assessment_id(client, headers, kind)
    response = client.put(
        f"/api/admin/special-assessments/{kind}/{assessment_id}/publish",
        headers=headers,
        json={"published": published},
    )
    assert response.status_code == 200, response.get_json()
    return response.get_json()


def _assessment_id(client, headers, kind):
    items = client.get("/api/admin/special-assessments", headers=headers).get_json()
    return next(item["id"] for item in items if item["kind"] == kind)


def test_sqlite_import_is_complete_idempotent_and_admin_managed(sqlite_assessment_app, sqlite_assessment_client):
    from backend.assessment_models import (
        SpecialAssessment,
        SpecialAssessmentAnswerKey,
        SpecialAssessmentOption,
        SpecialAssessmentOptionDimensionScore,
        SpecialAssessmentQuestion,
    )

    with sqlite_assessment_app.app_context():
        assert seed_assessment_banks(db.session) == []
        assert db.session.query(SpecialAssessment).count() == 3
        assert db.session.query(SpecialAssessmentQuestion).count() == 50
        assert db.session.query(SpecialAssessmentOption).count() == 200
        assert db.session.query(SpecialAssessmentAnswerKey).count() == 20
        assert db.session.query(SpecialAssessmentOptionDimensionScore).count() == 140

    admin_headers = _create_admin(sqlite_assessment_app, sqlite_assessment_client)
    admin_items = sqlite_assessment_client.get(
        "/api/admin/special-assessments",
        headers=admin_headers,
    ).get_json()
    assert [
        (item["kind"], item["questionCount"], item["attemptCount"], item["scoringAvailable"], item["reflectionOnly"])
        for item in admin_items
    ] == [
        ("behavioural", 15, 0, True, False),
        ("psychometric", 15, 0, False, True),
        ("technical", 20, 0, True, False),
    ]


def test_technical_scoring_privacy_ownership_and_dashboard_history(sqlite_assessment_app, sqlite_assessment_client):
    from backend.assessment_models import SpecialAssessmentAttempt

    student_id = _register(sqlite_assessment_client, "technical-student@example.test")
    student_headers = _login(sqlite_assessment_client, "technical-student@example.test")
    other_email = "other-assessment-student@example.test"
    _register(sqlite_assessment_client, other_email)
    other_headers = _login(sqlite_assessment_client, other_email)
    admin_headers = _create_admin(sqlite_assessment_app, sqlite_assessment_client)
    technical_id = _assessment_id(sqlite_assessment_client, admin_headers, "technical")

    assert sqlite_assessment_client.get("/api/special-assessments/technical").status_code == 401
    assert sqlite_assessment_client.get(
        "/api/admin/special-assessments",
        headers=student_headers,
    ).status_code == 403
    _publish(sqlite_assessment_client, admin_headers, "technical")

    listed = sqlite_assessment_client.get(
        "/api/special-assessments/technical",
        headers=student_headers,
    )
    assert listed.status_code == 200
    assert listed.get_json()[0]["questionCount"] == 20
    assert not {"correctAnswer", "correctIndex", "answerKey", "explanation"} & listed.get_json()[0].keys()

    started = sqlite_assessment_client.post(
        "/api/special-assessments/technical/start",
        headers=student_headers,
        json={"assessmentId": technical_id},
    )
    assert started.status_code == 201, started.get_json()
    attempt = started.get_json()
    assert len(attempt["questions"]) == 20
    for question in attempt["questions"]:
        assert not {"correctAnswer", "correctIndex", "answerKey", "explanation"} & question.keys()
        assert all(isinstance(option, str) for option in question["options"])

    with sqlite_assessment_app.app_context():
        record = db.session.get(SpecialAssessmentAttempt, attempt["id"])
        correct_indices = []
        for item in record.question_snapshot:
            question = next(question for question in record.assessment.questions if question.id == item["question_id"])
            option_ids = item["option_ids"]
            correct_indices.append(option_ids.index(question.answer_key.correct_option_id))
    answers = correct_indices.copy()
    answers[0] = (answers[0] + 1) % len(attempt["questions"][0]["options"])
    invalid = answers.copy()
    invalid[1] = True
    assert sqlite_assessment_client.post(
        "/api/special-assessments/technical/submit",
        headers=student_headers,
        json={"attemptId": attempt["id"], "answers": invalid},
    ).status_code == 400

    assert sqlite_assessment_client.post(
        "/api/special-assessments/technical/submit",
        headers=other_headers,
        json={"attemptId": attempt["id"], "answers": answers},
    ).status_code == 404
    result_response = sqlite_assessment_client.post(
        "/api/special-assessments/technical/submit",
        headers=student_headers,
        json={"attemptId": attempt["id"], "answers": answers},
    )
    assert result_response.status_code == 200, result_response.get_json()
    result = result_response.get_json()
    assert (result["correct"], result["wrong"], result["scoreObtained"], result["score"]) == (19, 1, 18.75, 93.75)
    assert all(item["correct"] is None for item in result["review"])
    assert all(not {"correctAnswer", "answerKey", "explanation"} & item.keys() for item in result["review"])

    repeated = sqlite_assessment_client.post(
        "/api/special-assessments/technical/submit",
        headers=student_headers,
        json={"attemptId": attempt["id"], "answers": answers},
    )
    assert repeated.status_code == 200
    assert repeated.get_json()["score"] == result["score"]
    assert sqlite_assessment_client.get(
        "/api/special-assessments/technical/results",
        headers=other_headers,
    ).get_json() == []
    assert sqlite_assessment_client.get(
        "/api/special-assessments/technical/results",
        headers=student_headers,
    ).get_json()[0]["score"] == 93.75
    dashboard = sqlite_assessment_client.get(
        "/api/student/dashboard",
        headers=student_headers,
    ).get_json()
    assert any(item["id"] == attempt["id"] for item in dashboard["assessmentResults"])
    assert any(item["category"] == "Technical" for item in dashboard["upcomingAssessments"])
    report = sqlite_assessment_client.get(
        "/api/student/reports/technical",
        headers=student_headers,
    ).get_json()["data"]["results"]
    assert report[0]["score"] == 93.75

    with sqlite_assessment_app.app_context():
        profile_id = db.session.get(User, student_id).profile.id
    admin_results = sqlite_assessment_client.get(
        f"/api/admin/special-assessments/technical/{profile_id}/results",
        headers=admin_headers,
    )
    assert admin_results.status_code == 200
    assert len(admin_results.get_json()) == 1
    assert sqlite_assessment_client.get(
        f"/api/admin/special-assessments/technical/{profile_id}/results",
        headers=student_headers,
    ).status_code == 403


def test_behavioural_scoring_and_psychometric_reflection_only(sqlite_assessment_app, sqlite_assessment_client):
    student_email = "reflection-student@example.test"
    _register(sqlite_assessment_client, student_email)
    student_headers = _login(sqlite_assessment_client, student_email)
    admin_headers = _create_admin(sqlite_assessment_app, sqlite_assessment_client)
    behavioural_id = _assessment_id(sqlite_assessment_client, admin_headers, "behavioural")
    psychometric_id = _assessment_id(sqlite_assessment_client, admin_headers, "psychometric")
    _publish(sqlite_assessment_client, admin_headers, "behavioural")

    behavioural_start = sqlite_assessment_client.post(
        "/api/special-assessments/behavioural/start",
        headers=student_headers,
        json={"assessmentId": behavioural_id},
    )
    assert behavioural_start.status_code == 201, behavioural_start.get_json()
    behavioural_attempt = behavioural_start.get_json()
    behavioural_result = sqlite_assessment_client.post(
        "/api/special-assessments/behavioural/submit",
        headers=student_headers,
        json={"attemptId": behavioural_attempt["id"], "answers": [0] * len(behavioural_attempt["questions"])},
    )
    assert behavioural_result.status_code == 200, behavioural_result.get_json()
    behavioural_body = behavioural_result.get_json()
    assert len(behavioural_body["dimensions"]) == 8
    assert all(0 <= dimension["score"] <= 100 for dimension in behavioural_body["dimensions"])
    assert all(item["correct"] is None for item in behavioural_body["review"])
    assert any(item["interpretation"] for item in behavioural_body["review"])

    published = _publish(sqlite_assessment_client, admin_headers, "psychometric")
    assert published["reflectionOnly"] is True
    psychometric_start = sqlite_assessment_client.post(
        "/api/special-assessments/psychometric/start",
        headers=student_headers,
        json={"assessmentId": psychometric_id},
    )
    assert psychometric_start.status_code == 201, psychometric_start.get_json()
    psychometric_attempt = psychometric_start.get_json()
    psychometric_result = sqlite_assessment_client.post(
        "/api/special-assessments/psychometric/submit",
        headers=student_headers,
        json={"attemptId": psychometric_attempt["id"], "answers": [0] * len(psychometric_attempt["questions"])},
    )
    assert psychometric_result.status_code == 200, psychometric_result.get_json()
    psychometric_body = psychometric_result.get_json()
    assert psychometric_body["score"] is None
    assert psychometric_body["dimensions"] == []
    assert psychometric_body["categories"] == []
    assert "no option-to-dimension scoring mappings" in psychometric_body["note"]
    assert all(item["correct"] is None for item in psychometric_body["review"])
    assert any(item["interpretation"] for item in psychometric_body["review"])

    dashboard = sqlite_assessment_client.get(
        "/api/student/dashboard",
        headers=student_headers,
    ).get_json()
    assert {item["category"] for item in dashboard["assessmentResults"]} >= {"Behavioural", "Psychometric"}
    assert sqlite_assessment_client.get(
        "/api/student/reports/psychometric",
        headers=student_headers,
    ).get_json()["data"]["results"][0]["dimensions"] == []
    _publish(sqlite_assessment_client, admin_headers, "psychometric", published=False)
    assert sqlite_assessment_client.get(
        "/api/special-assessments/psychometric",
        headers=student_headers,
    ).get_json() == []


def test_dimension_scores_use_configured_linear_scale():
    scores = [
        {"dimension_id": "COMM", "score": 4},
        {"dimension_id": "COMM", "score": 2},
        {"dimension_id": "TEAM", "score": 3},
    ]
    dimensions = [
        {"id": "COMM", "name": "Communication"},
        {"id": "TEAM", "name": "Teamwork"},
        {"id": "LEAD", "name": "Leadership"},
    ]

    result = normalise_dimension_scores(scores, dimensions, min_score=1, max_score=4, scale=100)

    assert result == [
        {"id": "COMM", "name": "Communication", "score": 66.7, "average": 3.0, "responses": 2},
        {"id": "TEAM", "name": "Teamwork", "score": 66.7, "average": 3.0, "responses": 1},
    ]


def test_dimension_scores_skip_dimensions_without_mapped_responses():
    result = normalise_dimension_scores(
        [{"dimension_id": 1, "score": 1}],
        [{"id": 1, "name": "Dimension A"}, {"id": 2, "name": "Dimension B"}],
    )
    assert len(result) == 1
    assert result[0]["score"] == 0.0


def test_mysql_imports_are_non_destructive_and_target_student_profile_id():
    root = Path(__file__).resolve().parents[2]
    paths = [
        root / "database/mysql/technical_assessment.sql",
        root / "database/mysql/behavioural_assessment.sql",
        root / "database/mysql/psychometric_assessment.sql",
    ]
    for path in paths:
        sql = path.read_text(encoding="utf-8")
        assert "drop table" not in sql.lower(), path.name
        assert "student_profiles(id)" in sql, path.name
        assert "CREATE TABLE IF NOT EXISTS" in sql, path.name
        assert "INSERT IGNORE INTO" in sql, path.name


def test_technical_import_uses_namespaced_tables():
    root = Path(__file__).resolve().parents[2]
    sql = (root / "database/mysql/technical_assessment.sql").read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS tech_assessments" in sql
    assert "CREATE TABLE IF NOT EXISTS tech_questions" in sql
    assert "CREATE TABLE IF NOT EXISTS tech_assessment_attempts" in sql
    assert "CREATE TABLE IF NOT EXISTS assessments (" not in sql, sql[:120]
