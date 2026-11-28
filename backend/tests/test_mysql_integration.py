import os
import uuid

import pytest
from sqlalchemy import inspect, make_url, select, text

from backend import create_app
from backend.extensions import db


TEST_JWT_SECRET = 'mysql-integration-only-secret-key-0123456789'


@pytest.fixture(scope='module')
def mysql_app():
    database_url = os.getenv('STUDENTIQ_MYSQL_TEST_URL')
    if not database_url:
        pytest.skip('Set STUDENTIQ_MYSQL_TEST_URL to an isolated MySQL test database.')

    database_name = make_url(database_url).database or ''
    if not database_name.endswith('_test'):
        raise RuntimeError('The MySQL integration URL must target a database ending in _test.')

    app = create_app({
        'TESTING': True,
        'JWT_AUTH_MODE': 'bearer',
        'SQLALCHEMY_DATABASE_URI': database_url,
        'JWT_SECRET_KEY': TEST_JWT_SECRET,
    })
    with app.app_context():
        required_tables = {
            'alembic_version',
            'users',
            'student_profiles',
            'academic_records',
            'special_assessments',
            'special_assessment_questions',
            'special_assessment_options',
            'special_assessment_answer_keys',
            'special_assessment_attempts',
            'special_assessment_results',
        }
        missing = required_tables - set(inspect(db.engine).get_table_names())
        assert not missing, f'MySQL test schema is missing tables: {sorted(missing)}'
        revision = db.session.execute(text('SELECT version_num FROM alembic_version')).scalar_one()
        assert revision == '9c4a17d2e6f1', f'Expected current schema revision, found {revision}.'

    yield app

    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def _auth(client, email, password='IntegrationPassword123!'):
    response = client.post('/api/auth/login', json={'email': email, 'password': password})
    assert response.status_code == 200, response.get_json()
    return {'Authorization': f"Bearer {response.get_json()['access_token']}"}


def test_mysql_assessment_persistence_and_answer_key_privacy(mysql_app):
    from backend.assessment_models import (
        SpecialAssessment,
        SpecialAssessmentAttempt,
        SpecialAssessmentQuestion,
    )
    from backend.models import User

    with mysql_app.app_context():
        assessment = db.session.scalar(
            select(SpecialAssessment)
            .where(SpecialAssessment.kind == 'technical')
            .order_by(SpecialAssessment.id)
        )
        assert assessment is not None, 'Import the assessment banks before running this test.'
        assessment_id = assessment.id
        was_published = assessment.is_published

    client = mysql_app.test_client()
    suffix = uuid.uuid4().hex
    student_email = f'mysql-student-{suffix}@example.test'
    other_email = f'mysql-other-{suffix}@example.test'
    admin_email = f'mysql-admin-{suffix}@example.test'
    password = 'IntegrationPassword123!'
    admin_headers = None

    try:
        assert client.post(
            '/api/auth/register',
            json={'name': 'MySQL Integration Student', 'email': student_email, 'password': password},
        ).status_code == 201
        assert client.post(
            '/api/auth/register',
            json={'name': 'MySQL Integration Other', 'email': other_email, 'password': password},
        ).status_code == 201

        with mysql_app.app_context():
            admin = User(name='MySQL Integration Admin', email=admin_email, role='admin')
            admin.set_password(password)
            db.session.add(admin)
            db.session.commit()
            student = db.session.scalar(select(User).filter_by(email=student_email))
            profile_id = student.profile.id

        student_headers = _auth(client, student_email, password)
        other_headers = _auth(client, other_email, password)
        admin_headers = _auth(client, admin_email, password)

        assert client.put(
            f'/api/admin/special-assessments/technical/{assessment_id}/publish',
            headers=admin_headers,
            json={'published': True},
        ).status_code == 200
        started = client.post(
            '/api/special-assessments/technical/start',
            headers=student_headers,
            json={'assessmentId': assessment_id},
        )
        assert started.status_code == 201, started.get_json()
        attempt = started.get_json()
        assert attempt['questions']
        assert all(
            not {'correctAnswer', 'correctIndex', 'explanation'} & question.keys()
            for question in attempt['questions']
        )

        with mysql_app.app_context():
            saved_attempt = db.session.get(SpecialAssessmentAttempt, attempt['id'])
            answers = []
            for item in saved_attempt.question_snapshot:
                question = db.session.get(SpecialAssessmentQuestion, item['question_id'])
                assert question.answer_key is not None
                answers.append(item['option_ids'].index(question.answer_key.correct_option_id))

        submitted = client.post(
            '/api/special-assessments/technical/submit',
            headers=student_headers,
            json={'attemptId': attempt['id'], 'answers': answers},
        )
        assert submitted.status_code == 200, submitted.get_json()
        result = submitted.get_json()
        assert result['score'] == 100
        assert all(item['correct'] is None for item in result['review'])
        assert client.get(
            '/api/special-assessments/technical/results',
            headers=other_headers,
        ).get_json() == []
        assert client.post(
            '/api/special-assessments/technical/submit',
            headers=other_headers,
            json={'attemptId': attempt['id'], 'answers': answers},
        ).status_code == 404

        admin_results = client.get(
            f'/api/admin/special-assessments/technical/{profile_id}/results',
            headers=admin_headers,
        )
        assert admin_results.status_code == 200
        assert len(admin_results.get_json()) == 1

        restarted_app = create_app({
            'TESTING': True,
            'JWT_AUTH_MODE': 'bearer',
            'SQLALCHEMY_DATABASE_URI': mysql_app.config['SQLALCHEMY_DATABASE_URI'],
            'JWT_SECRET_KEY': TEST_JWT_SECRET,
        })
        restarted_client = restarted_app.test_client()
        persisted = restarted_client.get(
            '/api/special-assessments/technical/results',
            headers=_auth(restarted_client, student_email, password),
        )
        assert persisted.status_code == 200
        assert len(persisted.get_json()) == 1
        assert persisted.get_json()[0]['score'] == 100
        with restarted_app.app_context():
            db.session.remove()
            db.engine.dispose()
    finally:
        if admin_headers is not None:
            restored = client.put(
                f'/api/admin/special-assessments/technical/{assessment_id}/publish',
                headers=admin_headers,
                json={'published': was_published},
            )
            assert restored.status_code == 200, restored.get_json()
