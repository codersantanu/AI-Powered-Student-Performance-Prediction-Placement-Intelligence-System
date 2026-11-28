"""Add portable imported assessment banks and attempt records.

Revision ID: 9c4a17d2e6f1
Revises: 53dc7fa208d7
"""
from alembic import op
import sqlalchemy as sa


revision = '9c4a17d2e6f1'
down_revision = '53dc7fa208d7'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'special_assessments',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('source_id', sa.String(length=40), nullable=False),
        sa.Column('source_code', sa.String(length=80), nullable=True),
        sa.Column('version', sa.String(length=30), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('target_group', sa.String(length=80), nullable=True),
        sa.Column('duration_seconds', sa.Integer(), nullable=False),
        sa.Column('is_published', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('kind', 'source_id', name='uq_special_assessment_source'),
    )
    op.create_index('ix_special_assessments_kind', 'special_assessments', ['kind'])

    op.create_table(
        'special_assessment_dimensions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('assessment_id', sa.Integer(), nullable=False),
        sa.Column('source_key', sa.String(length=40), nullable=False),
        sa.Column('code', sa.String(length=40), nullable=True),
        sa.Column('name', sa.String(length=160), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('display_order', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['assessment_id'], ['special_assessments.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('assessment_id', 'source_key', name='uq_special_dimension_source'),
    )
    op.create_index('ix_special_assessment_dimensions_assessment_id', 'special_assessment_dimensions', ['assessment_id'])

    op.create_table(
        'special_assessment_questions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('assessment_id', sa.Integer(), nullable=False),
        sa.Column('source_key', sa.String(length=40), nullable=False),
        sa.Column('code', sa.String(length=80), nullable=True),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('explores', sa.Text(), nullable=True),
        sa.Column('question_type', sa.String(length=30), nullable=False),
        sa.Column('difficulty', sa.String(length=20), nullable=True),
        sa.Column('category', sa.String(length=160), nullable=False),
        sa.Column('topic', sa.String(length=160), nullable=False),
        sa.Column('marks', sa.Float(), nullable=False),
        sa.Column('negative_marks', sa.Float(), nullable=False),
        sa.Column('display_order', sa.Integer(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.CheckConstraint('marks >= 0 AND negative_marks >= 0', name='ck_special_question_marks'),
        sa.ForeignKeyConstraint(['assessment_id'], ['special_assessments.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('assessment_id', 'source_key', name='uq_special_question_source'),
    )
    op.create_index('ix_special_assessment_questions_assessment_id', 'special_assessment_questions', ['assessment_id'])

    op.create_table(
        'special_assessment_options',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('question_id', sa.Integer(), nullable=False),
        sa.Column('source_key', sa.String(length=40), nullable=False),
        sa.Column('label', sa.String(length=20), nullable=True),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('interpretation', sa.Text(), nullable=True),
        sa.Column('display_order', sa.Integer(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['question_id'], ['special_assessment_questions.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('question_id', 'source_key', name='uq_special_option_source'),
        sa.UniqueConstraint('question_id', 'display_order', name='uq_special_option_order'),
    )
    op.create_index('ix_special_assessment_options_question_id', 'special_assessment_options', ['question_id'])

    op.create_table(
        'special_assessment_answer_keys',
        sa.Column('question_id', sa.Integer(), primary_key=True),
        sa.Column('correct_option_id', sa.Integer(), nullable=False, unique=True),
        sa.Column('explanation', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['question_id'], ['special_assessment_questions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['correct_option_id'], ['special_assessment_options.id']),
    )

    op.create_table(
        'special_assessment_option_dimension_scores',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('option_id', sa.Integer(), nullable=False),
        sa.Column('dimension_id', sa.Integer(), nullable=False),
        sa.Column('score', sa.Float(), nullable=False),
        sa.CheckConstraint('score >= 1 AND score <= 4', name='ck_special_dimension_score'),
        sa.ForeignKeyConstraint(['option_id'], ['special_assessment_options.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['dimension_id'], ['special_assessment_dimensions.id'], ondelete='CASCADE'),
        sa.UniqueConstraint('option_id', 'dimension_id', name='uq_special_option_dimension'),
    )
    op.create_index('ix_special_assessment_option_dimension_scores_option_id', 'special_assessment_option_dimension_scores', ['option_id'])
    op.create_index('ix_special_assessment_option_dimension_scores_dimension_id', 'special_assessment_option_dimension_scores', ['dimension_id'])

    op.create_table(
        'special_assessment_scoring_configs',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('assessment_id', sa.Integer(), nullable=False, unique=True),
        sa.Column('scoring_method', sa.String(length=60), nullable=True),
        sa.Column('apply_negative_marking', sa.Boolean(), nullable=True),
        sa.Column('allow_negative_total', sa.Boolean(), nullable=True),
        sa.Column('pass_percentage', sa.Float(), nullable=True),
        sa.Column('excellent_percentage', sa.Float(), nullable=True),
        sa.Column('good_percentage', sa.Float(), nullable=True),
        sa.Column('intermediate_percentage', sa.Float(), nullable=True),
        sa.Column('min_score', sa.Float(), nullable=True),
        sa.Column('max_score', sa.Float(), nullable=True),
        sa.Column('normalization_scale', sa.Float(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['assessment_id'], ['special_assessments.id'], ondelete='CASCADE'),
    )

    op.create_table(
        'special_assessment_attempts',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('assessment_id', sa.Integer(), nullable=False),
        sa.Column('student_profile_id', sa.Integer(), nullable=False),
        sa.Column('attempt_number', sa.Integer(), nullable=False),
        sa.Column('question_snapshot', sa.JSON(), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.ForeignKeyConstraint(['assessment_id'], ['special_assessments.id']),
        sa.ForeignKeyConstraint(['student_profile_id'], ['student_profiles.id'], ondelete='CASCADE'),
        sa.UniqueConstraint(
            'assessment_id',
            'student_profile_id',
            'attempt_number',
            name='uq_special_student_attempt',
        ),
    )
    op.create_index('ix_special_assessment_attempts_assessment_id', 'special_assessment_attempts', ['assessment_id'])
    op.create_index('ix_special_assessment_attempts_student_profile_id', 'special_assessment_attempts', ['student_profile_id'])

    op.create_table(
        'special_assessment_responses',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('attempt_id', sa.Integer(), nullable=False),
        sa.Column('question_id', sa.Integer(), nullable=False),
        sa.Column('selected_option_id', sa.Integer(), nullable=True),
        sa.Column('is_correct', sa.Boolean(), nullable=True),
        sa.Column('awarded_marks', sa.Float(), nullable=True),
        sa.Column('answered_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['attempt_id'], ['special_assessment_attempts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['question_id'], ['special_assessment_questions.id']),
        sa.ForeignKeyConstraint(['selected_option_id'], ['special_assessment_options.id']),
        sa.UniqueConstraint('attempt_id', 'question_id', name='uq_special_attempt_question'),
    )
    op.create_index('ix_special_assessment_responses_attempt_id', 'special_assessment_responses', ['attempt_id'])

    op.create_table(
        'special_assessment_results',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('attempt_id', sa.Integer(), nullable=False, unique=True),
        sa.Column('result_json', sa.JSON(), nullable=False),
        sa.Column('evaluated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['attempt_id'], ['special_assessment_attempts.id'], ondelete='CASCADE'),
    )


def downgrade():
    op.drop_table('special_assessment_results')
    op.drop_index('ix_special_assessment_responses_attempt_id', table_name='special_assessment_responses')
    op.drop_table('special_assessment_responses')
    op.drop_index('ix_special_assessment_attempts_student_profile_id', table_name='special_assessment_attempts')
    op.drop_index('ix_special_assessment_attempts_assessment_id', table_name='special_assessment_attempts')
    op.drop_table('special_assessment_attempts')
    op.drop_table('special_assessment_scoring_configs')
    op.drop_index('ix_special_assessment_option_dimension_scores_dimension_id', table_name='special_assessment_option_dimension_scores')
    op.drop_index('ix_special_assessment_option_dimension_scores_option_id', table_name='special_assessment_option_dimension_scores')
    op.drop_table('special_assessment_option_dimension_scores')
    op.drop_table('special_assessment_answer_keys')
    op.drop_index('ix_special_assessment_options_question_id', table_name='special_assessment_options')
    op.drop_table('special_assessment_options')
    op.drop_index('ix_special_assessment_questions_assessment_id', table_name='special_assessment_questions')
    op.drop_table('special_assessment_questions')
    op.drop_index('ix_special_assessment_dimensions_assessment_id', table_name='special_assessment_dimensions')
    op.drop_table('special_assessment_dimensions')
    op.drop_index('ix_special_assessments_kind', table_name='special_assessments')
    op.drop_table('special_assessments')
