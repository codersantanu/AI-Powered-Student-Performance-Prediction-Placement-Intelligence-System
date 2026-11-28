from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, UniqueConstraint

from .extensions import db


def _utcnow():
    return datetime.now(timezone.utc)


class SpecialAssessment(db.Model):
    __tablename__ = 'special_assessments'
    __table_args__ = (
        UniqueConstraint('kind', 'source_id', name='uq_special_assessment_source'),
    )

    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(20), nullable=False, index=True)
    source_id = db.Column(db.String(40), nullable=False)
    source_code = db.Column(db.String(80), nullable=True)
    version = db.Column(db.String(30), nullable=False, default='1.0')
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    target_group = db.Column(db.String(80), nullable=True)
    duration_seconds = db.Column(db.Integer, nullable=False)
    is_published = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    dimensions = db.relationship(
        'SpecialAssessmentDimension',
        back_populates='assessment',
        order_by='SpecialAssessmentDimension.display_order',
        cascade='all, delete-orphan',
    )
    questions = db.relationship(
        'SpecialAssessmentQuestion',
        back_populates='assessment',
        order_by='SpecialAssessmentQuestion.display_order',
        cascade='all, delete-orphan',
    )
    scoring_config = db.relationship(
        'SpecialAssessmentScoringConfig',
        back_populates='assessment',
        uselist=False,
        cascade='all, delete-orphan',
    )


class SpecialAssessmentDimension(db.Model):
    __tablename__ = 'special_assessment_dimensions'
    __table_args__ = (
        UniqueConstraint('assessment_id', 'source_key', name='uq_special_dimension_source'),
    )

    id = db.Column(db.Integer, primary_key=True)
    assessment_id = db.Column(
        db.Integer,
        db.ForeignKey('special_assessments.id', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    source_key = db.Column(db.String(40), nullable=False)
    code = db.Column(db.String(40), nullable=True)
    name = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=True)
    display_order = db.Column(db.Integer, nullable=False, default=0)

    assessment = db.relationship('SpecialAssessment', back_populates='dimensions')
    option_scores = db.relationship(
        'SpecialAssessmentOptionDimensionScore',
        back_populates='dimension',
        cascade='all, delete-orphan',
    )


class SpecialAssessmentQuestion(db.Model):
    __tablename__ = 'special_assessment_questions'
    __table_args__ = (
        UniqueConstraint('assessment_id', 'source_key', name='uq_special_question_source'),
        CheckConstraint('marks >= 0 AND negative_marks >= 0', name='ck_special_question_marks'),
    )

    id = db.Column(db.Integer, primary_key=True)
    assessment_id = db.Column(
        db.Integer,
        db.ForeignKey('special_assessments.id', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    source_key = db.Column(db.String(40), nullable=False)
    code = db.Column(db.String(80), nullable=True)
    text = db.Column(db.Text, nullable=False)
    explores = db.Column(db.Text, nullable=True)
    question_type = db.Column(db.String(30), nullable=False, default='single_choice')
    difficulty = db.Column(db.String(20), nullable=True)
    category = db.Column(db.String(160), nullable=False, default='')
    topic = db.Column(db.String(160), nullable=False, default='')
    marks = db.Column(db.Float, nullable=False, default=1.0)
    negative_marks = db.Column(db.Float, nullable=False, default=0.0)
    display_order = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    assessment = db.relationship('SpecialAssessment', back_populates='questions')
    options = db.relationship(
        'SpecialAssessmentOption',
        back_populates='question',
        order_by='SpecialAssessmentOption.display_order',
        cascade='all, delete-orphan',
    )
    answer_key = db.relationship(
        'SpecialAssessmentAnswerKey',
        back_populates='question',
        uselist=False,
        cascade='all, delete-orphan',
    )


class SpecialAssessmentOption(db.Model):
    __tablename__ = 'special_assessment_options'
    __table_args__ = (
        UniqueConstraint('question_id', 'source_key', name='uq_special_option_source'),
        UniqueConstraint('question_id', 'display_order', name='uq_special_option_order'),
    )

    id = db.Column(db.Integer, primary_key=True)
    question_id = db.Column(
        db.Integer,
        db.ForeignKey('special_assessment_questions.id', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    source_key = db.Column(db.String(40), nullable=False)
    label = db.Column(db.String(20), nullable=True)
    text = db.Column(db.Text, nullable=False)
    interpretation = db.Column(db.Text, nullable=True)
    display_order = db.Column(db.Integer, nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    question = db.relationship('SpecialAssessmentQuestion', back_populates='options')
    dimension_scores = db.relationship(
        'SpecialAssessmentOptionDimensionScore',
        back_populates='option',
        cascade='all, delete-orphan',
    )
    correct_for = db.relationship(
        'SpecialAssessmentAnswerKey',
        back_populates='correct_option',
        uselist=False,
    )


class SpecialAssessmentAnswerKey(db.Model):
    __tablename__ = 'special_assessment_answer_keys'

    question_id = db.Column(
        db.Integer,
        db.ForeignKey('special_assessment_questions.id', ondelete='CASCADE'),
        primary_key=True,
    )
    correct_option_id = db.Column(
        db.Integer,
        db.ForeignKey('special_assessment_options.id'),
        nullable=False,
        unique=True,
    )
    explanation = db.Column(db.Text, nullable=True)

    question = db.relationship('SpecialAssessmentQuestion', back_populates='answer_key')
    correct_option = db.relationship('SpecialAssessmentOption', back_populates='correct_for')


class SpecialAssessmentOptionDimensionScore(db.Model):
    __tablename__ = 'special_assessment_option_dimension_scores'
    __table_args__ = (
        UniqueConstraint('option_id', 'dimension_id', name='uq_special_option_dimension'),
        CheckConstraint('score >= 1 AND score <= 4', name='ck_special_dimension_score'),
    )

    id = db.Column(db.Integer, primary_key=True)
    option_id = db.Column(
        db.Integer,
        db.ForeignKey('special_assessment_options.id', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    dimension_id = db.Column(
        db.Integer,
        db.ForeignKey('special_assessment_dimensions.id', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    score = db.Column(db.Float, nullable=False)

    option = db.relationship('SpecialAssessmentOption', back_populates='dimension_scores')
    dimension = db.relationship('SpecialAssessmentDimension', back_populates='option_scores')


class SpecialAssessmentScoringConfig(db.Model):
    __tablename__ = 'special_assessment_scoring_configs'

    id = db.Column(db.Integer, primary_key=True)
    assessment_id = db.Column(
        db.Integer,
        db.ForeignKey('special_assessments.id', ondelete='CASCADE'),
        nullable=False,
        unique=True,
    )
    scoring_method = db.Column(db.String(60), nullable=True)
    apply_negative_marking = db.Column(db.Boolean, nullable=True)
    allow_negative_total = db.Column(db.Boolean, nullable=True)
    pass_percentage = db.Column(db.Float, nullable=True)
    excellent_percentage = db.Column(db.Float, nullable=True)
    good_percentage = db.Column(db.Float, nullable=True)
    intermediate_percentage = db.Column(db.Float, nullable=True)
    min_score = db.Column(db.Float, nullable=True)
    max_score = db.Column(db.Float, nullable=True)
    normalization_scale = db.Column(db.Float, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    assessment = db.relationship('SpecialAssessment', back_populates='scoring_config')


class SpecialAssessmentAttempt(db.Model):
    __tablename__ = 'special_assessment_attempts'
    __table_args__ = (
        UniqueConstraint(
            'assessment_id',
            'student_profile_id',
            'attempt_number',
            name='uq_special_student_attempt',
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    assessment_id = db.Column(
        db.Integer,
        db.ForeignKey('special_assessments.id'),
        nullable=False,
        index=True,
    )
    student_profile_id = db.Column(
        db.Integer,
        db.ForeignKey('student_profiles.id', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    attempt_number = db.Column(db.Integer, nullable=False, default=1)
    question_snapshot = db.Column(db.JSON, nullable=False)
    started_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)
    submitted_at = db.Column(db.DateTime(timezone=True), nullable=True)
    status = db.Column(db.String(20), nullable=False, default='in_progress')

    assessment = db.relationship('SpecialAssessment')
    responses = db.relationship(
        'SpecialAssessmentResponse',
        back_populates='attempt',
        order_by='SpecialAssessmentResponse.id',
        cascade='all, delete-orphan',
    )
    result = db.relationship(
        'SpecialAssessmentResult',
        back_populates='attempt',
        uselist=False,
        cascade='all, delete-orphan',
    )


class SpecialAssessmentResponse(db.Model):
    __tablename__ = 'special_assessment_responses'
    __table_args__ = (
        UniqueConstraint('attempt_id', 'question_id', name='uq_special_attempt_question'),
    )

    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(
        db.Integer,
        db.ForeignKey('special_assessment_attempts.id', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    question_id = db.Column(
        db.Integer,
        db.ForeignKey('special_assessment_questions.id'),
        nullable=False,
    )
    selected_option_id = db.Column(
        db.Integer,
        db.ForeignKey('special_assessment_options.id'),
        nullable=True,
    )
    is_correct = db.Column(db.Boolean, nullable=True)
    awarded_marks = db.Column(db.Float, nullable=True)
    answered_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    attempt = db.relationship('SpecialAssessmentAttempt', back_populates='responses')
    question = db.relationship('SpecialAssessmentQuestion')
    selected_option = db.relationship('SpecialAssessmentOption')


class SpecialAssessmentResult(db.Model):
    __tablename__ = 'special_assessment_results'

    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(
        db.Integer,
        db.ForeignKey('special_assessment_attempts.id', ondelete='CASCADE'),
        nullable=False,
        unique=True,
    )
    result_json = db.Column(db.JSON, nullable=False)
    evaluated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    attempt = db.relationship('SpecialAssessmentAttempt', back_populates='result')
