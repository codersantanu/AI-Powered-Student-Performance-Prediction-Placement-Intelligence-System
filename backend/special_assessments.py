"""Portable technical and reflective assessment APIs."""
from datetime import datetime, timezone

from flask import Blueprint, jsonify, request
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload, selectinload

from .assessment_models import (
    SpecialAssessment,
    SpecialAssessmentAnswerKey,
    SpecialAssessmentAttempt,
    SpecialAssessmentDimension,
    SpecialAssessmentOption,
    SpecialAssessmentOptionDimensionScore,
    SpecialAssessmentQuestion,
    SpecialAssessmentResponse,
    SpecialAssessmentResult,
)
from .assessment_results import special_result_public
from .extensions import db
from .validation import ApiError, admin_required, number, student_required

special_assessment_bp = Blueprint('special_assessments', __name__)
KINDS = {'technical', 'behavioural', 'psychometric'}
LABELS = {
    'technical': 'Technical',
    'behavioural': 'Behavioural',
    'psychometric': 'Psychometric',
}


def _kind(kind):
    if kind not in KINDS:
        raise ApiError('Choose technical, behavioural or psychometric.', 404)
    return kind


def _profile_id(user):
    if not user.profile:
        raise ApiError('Complete your student profile before starting an assessment.', 409)
    return user.profile.id


def _assessment(kind, assessment_id):
    return db.session.scalar(
        select(SpecialAssessment).where(
            SpecialAssessment.kind == kind,
            SpecialAssessment.id == assessment_id,
        )
    )


def _question_query():
    return select(SpecialAssessmentQuestion).options(
        selectinload(SpecialAssessmentQuestion.options).selectinload(
            SpecialAssessmentOption.dimension_scores
        ).joinedload(SpecialAssessmentOptionDimensionScore.dimension),
        selectinload(SpecialAssessmentQuestion.answer_key).joinedload(
            SpecialAssessmentAnswerKey.correct_option
        ),
    )


def _assessment_questions(assessment, active_only=True):
    query = _question_query().where(
        SpecialAssessmentQuestion.assessment_id == assessment.id
    )
    if active_only:
        query = query.where(SpecialAssessmentQuestion.is_active.is_(True))
    return list(db.session.scalars(
        query.order_by(SpecialAssessmentQuestion.display_order, SpecialAssessmentQuestion.id)
    ).all())


def _active_options(question):
    return sorted(
        (option for option in question.options if option.is_active),
        key=lambda option: (option.display_order, option.id),
    )


def _score_configuration_available(assessment):
    config = assessment.scoring_config
    if not config or not config.is_active:
        return False
    questions = _assessment_questions(assessment)
    if not questions:
        return False
    if assessment.kind == 'technical':
        return all(
            len(_active_options(question)) >= 2
            and question.answer_key is not None
            and question.answer_key.correct_option_id in {
                option.id for option in _active_options(question)
            }
            for question in questions
        ) and all(value is not None for value in (
            config.apply_negative_marking,
            config.allow_negative_total,
            config.pass_percentage,
            config.excellent_percentage,
            config.good_percentage,
            config.intermediate_percentage,
        ))

    dimensions = db.session.scalars(
        select(SpecialAssessmentDimension.id).where(
            SpecialAssessmentDimension.assessment_id == assessment.id
        )
    ).all()
    if not dimensions:
        return False
    mapped = set(db.session.scalars(
        select(SpecialAssessmentOptionDimensionScore.dimension_id)
        .join(SpecialAssessmentOption)
        .join(SpecialAssessmentQuestion)
        .where(
            SpecialAssessmentQuestion.assessment_id == assessment.id,
            SpecialAssessmentQuestion.is_active.is_(True),
            SpecialAssessmentOption.is_active.is_(True),
        )
        .distinct()
    ).all())
    return set(dimensions).issubset(mapped) and all(value is not None for value in (
        config.min_score,
        config.max_score,
        config.normalization_scale,
    ))


def public_special_assessment(assessment):
    question_count = db.session.scalar(
        select(func.count(SpecialAssessmentQuestion.id)).where(
            SpecialAssessmentQuestion.assessment_id == assessment.id,
            SpecialAssessmentQuestion.is_active.is_(True),
        )
    )
    return {
        'id': assessment.id,
        'title': assessment.title,
        'description': assessment.description or '',
        'category': LABELS[assessment.kind],
        'difficulty': 'Mixed' if assessment.kind == 'technical' else 'Situational',
        'duration': assessment.duration_seconds,
        'questionCount': question_count or 0,
        'dueAt': None,
        'scoringAvailable': _score_configuration_available(assessment),
    }


def _public_question(kind, question):
    options = _active_options(question)
    return {
        'id': question.id,
        'text': question.text,
        'options': [option.text for option in options],
        'category': question.category or LABELS[kind],
        'difficulty': question.difficulty or 'Situational',
    }


def _attempt_questions(attempt):
    snapshot = attempt.question_snapshot
    question_ids = [item['question_id'] for item in snapshot]
    question_by_id = {
        question.id: question
        for question in db.session.scalars(
            _question_query().where(SpecialAssessmentQuestion.id.in_(question_ids))
        ).all()
    }
    if len(question_by_id) != len(question_ids):
        raise ApiError('Some assessment questions are no longer available. Contact your administrator.', 409)
    ordered = []
    for item in snapshot:
        question = question_by_id[item['question_id']]
        options = {option.id: option for option in question.options}
        option_ids = item['option_ids']
        if any(option_id not in options for option_id in option_ids):
            raise ApiError('Some assessment options are no longer available. Contact your administrator.', 409)
        ordered.append((question, [options[option_id] for option_id in option_ids]))
    return ordered


def normalise_dimension_scores(score_rows, dimension_rows, min_score=1.0, max_score=4.0, scale=100.0):
    """Return dimension averages and the configured linear normalisation."""
    buckets = {}
    for item in score_rows:
        key = str(item['dimension_id'])
        buckets.setdefault(key, []).append(float(item['score']))
    result = []
    for dimension in dimension_rows:
        key = str(dimension['id'])
        values = buckets.get(key, [])
        if not values:
            continue
        average = sum(values) / len(values)
        normalised = (
            (average - min_score) / (max_score - min_score) * scale
            if max_score > min_score else 0
        )
        result.append({
            'id': dimension['id'],
            'name': dimension['name'],
            'score': round(max(0.0, min(scale, normalised)), 1),
            'average': round(average, 2),
            'responses': len(values),
        })
    return result


def _score_technical(attempt, assessment, ordered_questions, selected_options):
    config = assessment.scoring_config
    if not _score_configuration_available(assessment):
        raise ApiError('The technical assessment is missing a complete answer key or scoring configuration.', 409)

    total_correct = attempted = wrong = unanswered = 0
    maximum = total_score = 0.0
    category_totals = {}
    review = []
    responses = []
    for (question, options), selected_index in zip(ordered_questions, selected_options):
        selected = options[selected_index] if selected_index is not None else None
        marks = float(question.marks)
        negative = float(question.negative_marks)
        maximum += marks
        is_correct = selected is not None and selected.id == question.answer_key.correct_option_id
        if selected is None:
            unanswered += 1
            awarded = 0.0
            correct_value = None
        else:
            attempted += 1
            if is_correct:
                total_correct += 1
                awarded = marks
            else:
                wrong += 1
                awarded = -negative if config.apply_negative_marking else 0.0
            correct_value = is_correct
        total_score += awarded
        category = question.category or 'Technical'
        bucket = category_totals.setdefault(category, {'marks': 0.0, 'maximum': 0.0})
        bucket['marks'] += awarded
        bucket['maximum'] += marks
        responses.append(SpecialAssessmentResponse(
            attempt_id=attempt.id,
            question_id=question.id,
            selected_option_id=selected.id if selected else None,
            is_correct=correct_value,
            awarded_marks=round(awarded, 2),
        ))
        review.append({
            'question': question.text,
            'selected': selected.text if selected else 'Not answered',
            'correct': None,
        })

    if not config.allow_negative_total:
        total_score = max(0.0, total_score)
    percentage = total_score / maximum * 100 if maximum else 0.0
    bands = (
        (config.excellent_percentage, 'Excellent'),
        (config.good_percentage, 'Good'),
        (config.intermediate_percentage, 'Developing'),
        (config.pass_percentage, 'Pass'),
    )
    performance_band = next(
        (name for threshold, name in bands if percentage >= float(threshold)),
        'Needs improvement',
    )
    categories = [
        {
            'name': name,
            'score': round(max(0.0, min(100.0, values['marks'] / values['maximum'] * 100)), 1),
        }
        for name, values in category_totals.items()
        if values['maximum'] > 0
    ]
    return {
        'assessmentId': assessment.id,
        'title': assessment.title,
        'category': LABELS['technical'],
        'scoringType': 'technical',
        'score': round(percentage, 2),
        'correct': total_correct,
        'total': len(ordered_questions),
        'attempted': attempted,
        'wrong': wrong,
        'unanswered': unanswered,
        'maximumMarks': round(maximum, 2),
        'scoreObtained': round(total_score, 2),
        'performanceBand': performance_band,
        'categories': categories,
        'review': review,
        'note': 'Scored with the supplied answer key and negative-marking configuration. Correct answers are not disclosed.',
    }, responses


def _score_reflection(kind, attempt, assessment, ordered_questions, selected_options):
    config = assessment.scoring_config
    dimensions = list(db.session.scalars(
        select(SpecialAssessmentDimension)
        .where(SpecialAssessmentDimension.assessment_id == assessment.id)
        .order_by(SpecialAssessmentDimension.display_order, SpecialAssessmentDimension.id)
    ).all())
    score_rows = []
    responses = []
    review = []
    choices = []
    for (question, options), selected_index in zip(ordered_questions, selected_options):
        selected = options[selected_index] if selected_index is not None else None
        if selected:
            score_rows.extend(
                {'dimension_id': item.dimension_id, 'score': item.score}
                for item in selected.dimension_scores
            )
        responses.append(SpecialAssessmentResponse(
            attempt_id=attempt.id,
            question_id=question.id,
            selected_option_id=selected.id if selected else None,
        ))
        interpretation = selected.interpretation or '' if selected else ''
        review.append({
            'question': question.text,
            'selected': selected.text if selected else 'Not answered',
            'interpretation': interpretation,
            'correct': None,
        })
        if selected and kind == 'behavioural' and question.question_type == 'categorical':
            choices.append({
                'question': question.text,
                'choice': selected.text,
                'interpretation': interpretation,
            })

    dimension_scores = []
    if score_rows and config and config.min_score is not None and config.max_score is not None:
        dimension_rows = [{'id': item.id, 'name': item.name} for item in dimensions]
        dimension_scores = normalise_dimension_scores(
            score_rows,
            dimension_rows,
            float(config.min_score),
            float(config.max_score),
            float(config.normalization_scale or 100),
        )
    categories = [
        {'name': item['name'], 'score': item['score']}
        for item in dimension_scores
    ]
    if dimension_scores:
        note = (
            'Behavioural self-reflection summary. Dimension scores describe selected response tendencies; they are not an objective measure of character or job suitability.'
            if kind == 'behavioural' else
            'Situational self-reflection summary. This is not a clinically validated psychological instrument or a diagnosis.'
        )
    else:
        note = (
            'The supplied psychometric source includes questions and interpretations but no option-to-dimension scoring mappings. Responses are saved for reflection only; no dimension scores are calculated.'
        )
    return {
        'assessmentId': assessment.id,
        'title': assessment.title,
        'category': LABELS[kind],
        'scoringType': kind,
        'score': None,
        'correct': 0,
        'total': len(ordered_questions),
        'dimensions': dimension_scores,
        'categories': categories,
        'choices': choices,
        'review': review,
        'note': note,
    }, responses


@special_assessment_bp.get('/special-assessments/<kind>')
@student_required
def list_assessments(user, kind):
    kind = _kind(kind)
    assessments = db.session.scalars(
        select(SpecialAssessment)
        .where(
            SpecialAssessment.kind == kind,
            SpecialAssessment.is_published.is_(True),
        )
        .order_by(SpecialAssessment.id)
    ).all()
    return jsonify([public_special_assessment(assessment) for assessment in assessments])


@special_assessment_bp.post('/special-assessments/<kind>/start')
@student_required
def start_assessment(user, kind):
    kind = _kind(kind)
    data = request.get_json(silent=True) or {}
    assessment_id = number(data, 'assessmentId', 1, required=True, integer=True)
    assessment = _assessment(kind, assessment_id)
    if not assessment or not assessment.is_published:
        raise ApiError('This assessment is not available yet. Ask your administrator to publish it.', 404)
    profile_id = _profile_id(user)
    questions = _assessment_questions(assessment)
    if not questions:
        raise ApiError('This assessment has no active questions.', 409)
    if any(not _active_options(question) for question in questions):
        raise ApiError('Some questions have no active answer options. Contact your administrator.', 409)
    if kind in {'technical', 'behavioural'} and not _score_configuration_available(assessment):
        raise ApiError('This assessment is missing required scoring data. Contact your administrator.', 409)

    last_attempt = db.session.scalar(
        select(func.max(SpecialAssessmentAttempt.attempt_number)).where(
            SpecialAssessmentAttempt.assessment_id == assessment.id,
            SpecialAssessmentAttempt.student_profile_id == profile_id,
        )
    )
    snapshot = [
        {
            'question_id': question.id,
            'option_ids': [option.id for option in _active_options(question)],
        }
        for question in questions
    ]
    attempt = SpecialAssessmentAttempt(
        assessment_id=assessment.id,
        student_profile_id=profile_id,
        attempt_number=(last_attempt or 0) + 1,
        question_snapshot=snapshot,
        started_at=datetime.now(timezone.utc),
        status='in_progress',
    )
    db.session.add(attempt)
    db.session.commit()
    return jsonify(
        id=attempt.id,
        assessmentId=assessment.id,
        startedAt=attempt.started_at.isoformat(),
        submittedAt=None,
        duration=assessment.duration_seconds,
        questions=[_public_question(kind, question) for question in questions],
        result=None,
    ), 201


@special_assessment_bp.post('/special-assessments/<kind>/submit')
@student_required
def submit_assessment(user, kind):
    kind = _kind(kind)
    data = request.get_json(silent=True) or {}
    attempt_id = number(data, 'attemptId', 1, required=True, integer=True)
    profile_id = _profile_id(user)
    attempt = db.session.scalar(
        select(SpecialAssessmentAttempt)
        .options(
            joinedload(SpecialAssessmentAttempt.assessment),
            joinedload(SpecialAssessmentAttempt.result),
        )
        .where(
            SpecialAssessmentAttempt.id == attempt_id,
            SpecialAssessmentAttempt.student_profile_id == profile_id,
        )
        .with_for_update()
    )
    if not attempt or attempt.assessment.kind != kind:
        raise ApiError('Assessment attempt not found for this student.', 404)
    if attempt.result is not None:
        return jsonify(special_result_public(attempt)), 200
    if attempt.status != 'in_progress':
        raise ApiError('This assessment attempt is no longer available for submission.', 409)

    started_at = attempt.started_at
    if started_at.tzinfo is None:
        started_at = started_at.replace(tzinfo=timezone.utc)
    elapsed = (datetime.now(timezone.utc) - started_at).total_seconds()
    if elapsed > attempt.assessment.duration_seconds + 30:
        raise ApiError('The assessment time limit has ended. Your answers were not accepted.', 409)

    ordered_questions = _attempt_questions(attempt)
    answers = data.get('answers')
    if not isinstance(answers, list) or len(answers) != len(ordered_questions):
        raise ApiError('Submit one option index for every question; use null for unanswered items.')
    selected_options = []
    for (_, options), choice in zip(ordered_questions, answers):
        if choice is None:
            selected_options.append(None)
        elif isinstance(choice, bool) or not isinstance(choice, int) or not 0 <= choice < len(options):
            raise ApiError('Each answer must be a valid option index or null.')
        else:
            selected_options.append(choice)

    if kind == 'technical':
        result, response_rows = _score_technical(
            attempt,
            attempt.assessment,
            ordered_questions,
            selected_options,
        )
    else:
        result, response_rows = _score_reflection(
            kind,
            attempt,
            attempt.assessment,
            ordered_questions,
            selected_options,
        )
    db.session.add_all(response_rows)
    attempt.status = 'submitted'
    attempt.submitted_at = datetime.now(timezone.utc)
    db.session.add(SpecialAssessmentResult(attempt=attempt, result_json=result))
    db.session.commit()
    return jsonify(special_result_public(attempt)), 200


@special_assessment_bp.get('/special-assessments/<kind>/results')
@student_required
def assessment_results(user, kind):
    kind = _kind(kind)
    profile_id = _profile_id(user)
    attempts = db.session.scalars(
        select(SpecialAssessmentAttempt)
        .options(
            joinedload(SpecialAssessmentAttempt.assessment),
            joinedload(SpecialAssessmentAttempt.result),
        )
        .where(
            SpecialAssessmentAttempt.student_profile_id == profile_id,
            SpecialAssessmentAttempt.submitted_at.is_not(None),
            SpecialAssessmentAttempt.assessment.has(SpecialAssessment.kind == kind),
        )
        .order_by(SpecialAssessmentAttempt.submitted_at.desc(), SpecialAssessmentAttempt.id.desc())
    ).all()
    return jsonify([special_result_public(attempt) for attempt in attempts])


@special_assessment_bp.get('/admin/special-assessments/<kind>/<int:student_profile_id>/results')
@admin_required
def admin_assessment_results(user, kind, student_profile_id):
    kind = _kind(kind)
    attempts = db.session.scalars(
        select(SpecialAssessmentAttempt)
        .options(
            joinedload(SpecialAssessmentAttempt.assessment),
            joinedload(SpecialAssessmentAttempt.result),
        )
        .where(
            SpecialAssessmentAttempt.student_profile_id == student_profile_id,
            SpecialAssessmentAttempt.submitted_at.is_not(None),
            SpecialAssessmentAttempt.assessment.has(
                SpecialAssessment.kind == kind
            ),
        )
        .order_by(SpecialAssessmentAttempt.submitted_at.desc(), SpecialAssessmentAttempt.id.desc())
    ).all()
    if not attempts:
        from .models import StudentProfile
        if not db.session.get(StudentProfile, student_profile_id):
            raise ApiError('Student profile not found.', 404)
    return jsonify([special_result_public(attempt) for attempt in attempts])


@special_assessment_bp.get('/admin/special-assessments')
@admin_required
def admin_list_assessments(user):
    assessments = db.session.scalars(
        select(SpecialAssessment).order_by(SpecialAssessment.kind, SpecialAssessment.id)
    ).all()
    items = []
    for assessment in assessments:
        items.append({
            'kind': assessment.kind,
            'id': assessment.id,
            'title': assessment.title,
            'published': assessment.is_published,
            'questionCount': db.session.scalar(
                select(func.count(SpecialAssessmentQuestion.id)).where(
                    SpecialAssessmentQuestion.assessment_id == assessment.id,
                    SpecialAssessmentQuestion.is_active.is_(True),
                )
            ) or 0,
            'attemptCount': db.session.scalar(
                select(func.count(SpecialAssessmentAttempt.id)).where(
                    SpecialAssessmentAttempt.assessment_id == assessment.id,
                    SpecialAssessmentAttempt.submitted_at.is_not(None),
                )
            ) or 0,
            'scoringAvailable': _score_configuration_available(assessment),
            'reflectionOnly': assessment.kind == 'psychometric' and not _score_configuration_available(assessment),
        })
    return jsonify(items)


@special_assessment_bp.put('/admin/special-assessments/<kind>/<int:assessment_id>/publish')
@admin_required
def publish_assessment(user, kind, assessment_id):
    kind = _kind(kind)
    assessment = _assessment(kind, assessment_id)
    if not assessment:
        raise ApiError('Assessment not found.', 404)
    data = request.get_json(silent=True) or {}
    published = data.get('published')
    if not isinstance(published, bool):
        raise ApiError('published must be true or false.')
    reflection_only = kind == 'psychometric' and not _score_configuration_available(assessment)
    if published:
        questions = _assessment_questions(assessment)
        if not questions:
            raise ApiError('Add at least one active question before publishing.')
        if any(not _active_options(question) for question in questions):
            raise ApiError('Every active question must have at least one active answer option.', 409)
        if kind in {'technical', 'behavioural'} and not _score_configuration_available(assessment):
            raise ApiError('The assessment is missing required answer-key or dimension-scoring data.', 409)
    assessment.is_published = published
    db.session.commit()
    return jsonify(
        kind=kind,
        id=assessment.id,
        published=assessment.is_published,
        scoringAvailable=_score_configuration_available(assessment),
        reflectionOnly=reflection_only if published else False,
    )
