import pytest
from datetime import datetime, timedelta, timezone
from sqlalchemy import inspect
from backend import create_app
from backend.extensions import db
from backend.validation import ApiError, number


def test_app_factory_does_not_create_database_schema():
    app = create_app({
        'TESTING': True,
        'SQLALCHEMY_DATABASE_URI': 'sqlite://',
        'JWT_SECRET_KEY': 'test-only-secret-key-with-more-than-32-characters',
    })
    with app.app_context():
        assert inspect(db.engine).get_table_names() == []


@pytest.fixture()
def app():
    app = create_app({'TESTING': True, 'JWT_AUTH_MODE': 'bearer', 'SQLALCHEMY_DATABASE_URI': 'sqlite://', 'JWT_SECRET_KEY': 'test-only-secret-key-with-more-than-32-characters'})
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def register(client, email='student@example.com'):
    return client.post('/api/auth/register', json={'name': 'Test Student', 'email': email, 'password': 'SecurePassword123!'})


def login(client, email='student@example.com', password='SecurePassword123!'):
    return client.post('/api/auth/login', json={'email': email, 'password': password})


def auth_header(response):
    return {'Authorization': f"Bearer {response.get_json()['access_token']}"}


def test_health_confirms_database_connection(client):
    response = client.get('/api/health')
    assert response.status_code == 200
    assert response.get_json() == {'status': 'ok', 'service': 'StudentIQ API', 'database': 'ok'}


def make_admin(app):
    from backend.models import User
    user = User(name='Administrator', email='admin@example.com', role='admin')
    user.set_password('AdminPassword123!')
    db.session.add(user)
    db.session.commit()
    return user.id


def test_registration_login_and_session(client):
    assert register(client).status_code == 201
    response = login(client)
    assert response.status_code == 200
    assert response.get_json()['user']['role'] == 'student'
    headers = auth_header(response)
    assert client.get('/api/auth/session', headers=headers).status_code == 200
    assert client.get('/api/auth/me', headers=headers).get_json()['user']['email'] == 'student@example.com'
    assert client.get('/api/auth/session', headers=headers).status_code == 200
    assert client.post('/api/auth/logout', headers=headers).status_code == 200
    assert client.get('/api/auth/me', headers=headers).status_code == 401


def test_cookie_auth_does_not_return_access_jwt_to_javascript():
    app = create_app({
        'TESTING': True,
        'JWT_AUTH_MODE': 'cookie',
        'SQLALCHEMY_DATABASE_URI': 'sqlite://',
        'JWT_SECRET_KEY': 'test-only-secret-key-with-more-than-32-characters',
    })
    with app.app_context():
        db.create_all()
        client = app.test_client()
        assert register(client).status_code == 201
        response = login(client)
        assert response.status_code == 200
        assert 'access_token' not in response.get_json()
        assert 'access_token_cookie=' in '\n'.join(response.headers.getlist('Set-Cookie'))
        assert 'HttpOnly' in '\n'.join(response.headers.getlist('Set-Cookie'))
        assert client.get('/api/auth/me').status_code == 200

        csrf_token = response.get_json()['csrf_token']
        assert client.post('/api/auth/logout').status_code == 401
        assert client.post(
            '/api/auth/logout',
            headers={'X-CSRF-TOKEN': csrf_token},
        ).status_code == 200
        assert client.get('/api/auth/me').status_code == 401
        db.session.remove()
        db.drop_all()


def test_integer_validation_rejects_fractional_numbers():
    with pytest.raises(ApiError, match='must be an integer'):
        number({'semester': 1.5}, 'semester', integer=True)
    with pytest.raises(ApiError, match='must be an integer'):
        number({'semester': '1.5'}, 'semester', integer=True)


def test_duplicate_registration(client):
    assert register(client).status_code == 201
    assert register(client).status_code == 409


def test_protected_routes(client):
    assert client.get('/api/student/dashboard').status_code == 401
    register(client)
    response = login(client)
    headers = auth_header(response)
    assert client.get('/api/student/dashboard', headers=headers).status_code == 200
    assert client.get('/api/admin/students', headers=headers).status_code == 403


def test_role_from_database_not_client(client, app):
    response = register(client)
    user_id = response.get_json()['user']['id']
    headers = auth_header(login(client))
    from backend.models import User
    user = db.session.get(User, user_id)
    user.role = 'admin'
    db.session.commit()
    assert client.get('/api/admin/students', headers=headers).status_code == 200
    assert client.get('/api/admin/dashboard', headers=headers).status_code == 200


def test_profile_read_and_update(client):
    register(client)
    headers = auth_header(login(client))
    response = client.put('/api/student/profile', headers=headers, json={'name': 'Updated Student', 'phone': '1234567890', 'address': 'Address', 'skills': ['Python', 'SQL'], 'careerInterests': ['Data Science'], 'preferredRoles': ['Engineer']})
    assert response.status_code == 200
    assert response.get_json()['name'] == 'Updated Student'
    assert 'password_hash' not in response.get_json()


def test_study_session_crud_and_ownership(client, app):
    register(client)
    headers = auth_header(login(client))
    response = client.post('/api/student/study-sessions', headers=headers, json={'subject': 'Python', 'date': '2026-01-01', 'duration': 2.5, 'notes': 'Practice'})
    assert response.status_code == 201
    session_id = response.get_json()['id']
    assert client.put(f'/api/student/study-sessions/{session_id}', headers=headers, json={'subject': 'SQL', 'date': '2026-01-02', 'duration': 1.5, 'notes': 'Queries'}).status_code == 200
    register(client, 'other@example.com')
    other_headers = auth_header(login(client, 'other@example.com'))
    assert client.get('/api/student/study-sessions', headers=other_headers).get_json() == []
    assert client.delete(f'/api/student/study-sessions/{session_id}', headers=other_headers).status_code == 404
    assert client.delete(f'/api/student/study-sessions/{session_id}', headers=headers).status_code == 200


def test_technical_assessment_server_scoring(client, app):
    register(client)
    headers = auth_header(login(client))
    from backend.models import Assessment, AssessmentAttempt, Question
    question = Question(text='2 + 3 * 4 = ?', options=['20', '14', '24', '9'], correct_index=1, category='Python', difficulty='Basic', explanation='Multiply before adding.')
    db.session.add(question)
    db.session.commit()
    make_admin(app)
    admin_headers = auth_header(login(client, 'admin@example.com', 'AdminPassword123!'))
    published = client.post('/api/admin/assessments', headers=admin_headers, json={'title': 'Python check', 'category': 'Python', 'difficulty': 'Basic', 'durationMinutes': 10})
    assert published.status_code == 201
    assessment = db.session.get(Assessment, published.get_json()['id'])
    assessment.question_ids = [question.id]
    db.session.commit()
    started = client.post('/api/assessments/start', headers=headers, json={'assessmentId': assessment.id})
    assert started.status_code == 201
    body = started.get_json()
    assert 'correctIndex' not in body['questions'][0]
    assert 'explanation' not in body['questions'][0]
    result = client.post('/api/assessments/submit', headers=headers, json={'attemptId': body['id'], 'answers': [1]})
    assert result.status_code == 200
    assert result.get_json()['score'] == 100
    assert result.get_json()['correct'] == 1
    assert 'correctAnswer' not in result.get_json()['review'][0]
    assert 'explanation' not in result.get_json()['review'][0]
    assert result.get_json()['review'][0]['correct'] is None

    attempt = db.session.get(AssessmentAttempt, body['id'])
    legacy_result = dict(attempt.result)
    legacy_result['review'] = [{
        'question': 'Legacy question',
        'selected': 'Selected option',
        'correctAnswer': 'Private answer',
        'correctIndex': 1,
        'explanation': 'Private explanation',
        'correct': True,
    }]
    attempt.result = legacy_result
    db.session.commit()
    history = client.get('/api/assessments/results', headers=headers).get_json()[0]
    assert 'correctAnswer' not in history['review'][0]
    assert 'correctIndex' not in history['review'][0]
    assert 'explanation' not in history['review'][0]
    assert history['review'][0]['correct'] is None
    report = client.get('/api/student/reports/technical', headers=headers).get_json()
    assert 'correctAnswer' not in report['data']['results'][0]['review'][0]


def test_expired_generic_assessment_cannot_be_started(client):
    register(client)
    headers = auth_header(login(client))
    from backend.models import Assessment

    expired = Assessment(
        title='Expired assessment',
        category='Expired test',
        difficulty='Basic',
        duration=10,
        due_at=datetime.now(timezone.utc) - timedelta(minutes=1),
    )
    db.session.add(expired)
    db.session.commit()
    response = client.post(
        '/api/assessments/start',
        headers=headers,
        json={'assessmentId': expired.id},
    )
    assert response.status_code == 404
    assert response.get_json()['message'] == 'This assessment is no longer available.'


def test_admin_question_creation_validates_question_text(client, app):
    make_admin(app)
    headers = auth_header(login(client, 'admin@example.com', 'AdminPassword123!'))
    response = client.post(
        '/api/admin/questions',
        headers=headers,
        json={
            'options': ['A', 'B', 'C', 'D'],
            'correctIndex': 0,
            'category': 'Validation test',
            'difficulty': 'Basic',
        },
    )
    assert response.status_code == 400
    assert 'text must be a non-empty text value' in response.get_json()['message']


def test_admin_question_bank_crud(client, app):
    make_admin(app)
    headers = auth_header(login(client, 'admin@example.com', 'AdminPassword123!'))
    assert client.get('/api/admin/questions').status_code == 401
    assert client.get('/api/admin/questions', headers=headers).status_code == 200
    created = client.post(
        '/api/admin/questions',
        headers=headers,
        json={
            'text': 'Choose the correct answer.',
            'options': ['One', 'Two', 'Three', 'Four'],
            'correctIndex': 2,
            'category': 'Question CRUD',
            'difficulty': 'Intermediate',
            'explanation': 'The third option is correct.',
        },
    )
    assert created.status_code == 201
    question_id = created.get_json()['id']
    assert created.get_json()['correctIndex'] == 2
    updated = client.put(
        f'/api/admin/questions/{question_id}',
        headers=headers,
        json={
            'text': 'Choose the updated answer.',
            'options': ['Alpha', 'Beta', 'Gamma', 'Delta'],
            'correctIndex': 1,
            'category': 'Question CRUD updated',
            'difficulty': 'Advanced',
            'explanation': '',
        },
    )
    assert updated.status_code == 200
    assert updated.get_json()['text'] == 'Choose the updated answer.'
    assert updated.get_json()['correctIndex'] == 1
    assert client.delete(
        f'/api/admin/questions/{question_id}',
        headers=headers,
    ).status_code == 200
    assert client.get('/api/admin/questions', headers=headers).get_json() == []


def test_prediction_unavailable_without_model(client, monkeypatch):
    monkeypatch.setenv('MODEL_PATH', 'does-not-exist.joblib')
    import backend.ml
    backend.ml._model = None
    register(client)
    headers = auth_header(login(client))
    response = client.post('/api/predictions/generate', headers=headers, json={'target': 'placed', 'inputs': placement_inputs()})
    assert response.status_code == 503
    assert 'not connected' in response.get_json()['message']
    assert client.get('/api/predictions/model-metrics').get_json()['available'] is False


def placement_inputs():
    return {
        'class10marks': 80,
        'class12marks': 85,
        **{f'sem{i}': 70 + i for i in range(1, 9)},
        'techtest': 78,
        'behavioraltest': 82,
        'psycotest': 76,
    }


def test_placement_prediction_uses_verified_features_and_persists_history(client, monkeypatch):
    import backend.ml as ml

    class TestPlacementModel:
        classes_ = [0, 1]

        def predict(self, frame):
            assert list(frame.columns) == ml.FEATURE_NAMES
            return [1]

        def predict_proba(self, frame):
            return [[0.2, 0.8]]

    monkeypatch.setattr(ml, 'load_model', lambda: {
        'model': TestPlacementModel(),
        'feature_names': ml.FEATURE_NAMES,
        'target': 'placed',
        'selectedModel': 'TestPlacementModel',
        'metrics': None,
        'dataset': None,
        'version': 'test-version',
        'calibrated': False,
        'trainedAt': '',
    })
    register(client)
    headers = auth_header(login(client))

    response = client.post(
        '/api/predictions/generate',
        headers=headers,
        json={'target': 'placed', 'inputs': placement_inputs()},
    )
    assert response.status_code == 201
    result = response.get_json()
    assert result['outcome'] == 'Placed'
    assert result['placementProbability'] == 0.8
    assert result['nonPlacementProbability'] == 0.2
    assert result['probabilitiesCalibrated'] is False
    assert client.get('/api/predictions/history', headers=headers).get_json()[0]['id'] == result['id']


def test_placement_prediction_rejects_mismatched_target_and_input_contract(client):
    register(client)
    headers = auth_header(login(client))
    wrong_target = client.post(
        '/api/predictions/generate',
        headers=headers,
        json={'target': 'next_semester', 'inputs': placement_inputs()},
    )
    assert wrong_target.status_code == 400
    missing_input = placement_inputs()
    missing_input.pop('sem8')
    invalid = client.post(
        '/api/predictions/generate',
        headers=headers,
        json={'target': 'placed', 'inputs': missing_input},
    )
    assert invalid.status_code == 400


def test_reports_use_real_records(client):
    register(client)
    headers = auth_header(login(client))
    response = client.get('/api/student/reports/academic', headers=headers)
    assert response.status_code == 200
    assert response.get_json()['data']['records'] == []
    assert client.get('/api/student/reports/study', headers=headers).get_json()['data'] == {'sessions': [], 'totalHours': 0}
    pdf = client.get('/api/student/reports/academic/download', headers=headers)
    assert pdf.status_code == 200
    assert pdf.mimetype == 'application/pdf'
    assert len(client.get('/api/student/reports/history', headers=headers).get_json()) == 1


def test_pdf_reports_escape_user_text(client):
    from backend.reports import render_pdf

    pdf = render_pdf(
        'Student <Draft>',
        '<b>Unclosed student name',
        None,
        {'notes': ['An unclosed <i> user-provided tag']},
    )
    assert pdf.getvalue().startswith(b'%PDF')


def test_academic_records_use_frontend_field_names_and_populated_reports(client, app):
    student_id = register(client).get_json()['user']['id']
    student_headers = auth_header(login(client))
    make_admin(app)
    admin_headers = auth_header(login(client, 'admin@example.com', 'AdminPassword123!'))

    created = client.post(
        '/api/admin/academic-records',
        headers=admin_headers,
        json={
            'studentId': student_id,
            'semester': 2,
            'academicYear': '2025-2026',
            'sgpa': 8.25,
            'attendance': 90,
            'classesAttended': 45,
            'totalClasses': 50,
            'activeBacklogs': 0,
            'clearedBacklogs': 1,
            'class10': 88,
            'class12': 91,
            'subjects': [],
        },
    )
    assert created.status_code == 201
    assert created.get_json()['academicYear'] == '2025-2026'
    assert 'academic_year' not in created.get_json()

    student_records = client.get('/api/student/academic-records', headers=student_headers)
    assert student_records.status_code == 200
    assert student_records.get_json()[0]['classesAttended'] == 45
    assert student_records.get_json()[0]['activeBacklogs'] == 0

    report = client.get('/api/student/reports/academic', headers=student_headers)
    assert report.status_code == 200
    assert report.get_json()['data']['records'][0]['academicYear'] == '2025-2026'
    semester_report = client.get('/api/student/reports/semester', headers=student_headers)
    assert semester_report.status_code == 200
    assert semester_report.get_json()['data']['semesters'][0]['academicYear'] == '2025-2026'
    attendance_report = client.get('/api/student/reports/attendance', headers=student_headers)
    assert attendance_report.status_code == 200
    assert attendance_report.get_json()['data']['records'][0]['classesAttended'] == 45
    assert client.get('/api/admin/reports/download', headers=admin_headers).status_code == 200
    assert client.get('/api/student/reports/academic/download', headers=student_headers).mimetype == 'application/pdf'
