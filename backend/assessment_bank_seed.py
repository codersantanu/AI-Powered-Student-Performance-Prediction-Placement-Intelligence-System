import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE_FILES = {
    'technical': ROOT / 'database/Assesment_Questions_and_Answer/technical_assiesssment_test.sql',
    'behavioural': ROOT / 'database/Assesment_Questions_and_Answer/Behavioural_Assessment.sql',
    'psychometric': ROOT / 'database/Assesment_Questions_and_Answer/psychometric_assessment.sql',
}
_INSERT = re.compile(
    r'\bINSERT\s+(?:IGNORE\s+)?INTO\s+[`]?([A-Za-z0-9_]+)[`]?\s*'
    r'\((.*?)\)\s*VALUES\s*(.*?);',
    re.IGNORECASE | re.DOTALL,
)


def _skip_space_and_comments(source, index):
    while index < len(source):
        if source[index].isspace():
            index += 1
        elif source.startswith('--', index):
            newline = source.find('\n', index)
            index = len(source) if newline == -1 else newline + 1
        elif source.startswith('/*', index):
            close = source.find('*/', index + 2)
            if close == -1:
                raise ValueError('Unterminated SQL comment in assessment source.')
            index = close + 2
        else:
            break
    return index


def _parse_value(value):
    token = value.strip()
    if token.upper() == 'NULL':
        return None
    if token.upper() == 'TRUE':
        return True
    if token.upper() == 'FALSE':
        return False
    if re.fullmatch(r'[+-]?\d+', token):
        return int(token)
    if re.fullmatch(r'[+-]?(?:\d+\.\d*|\.\d+)(?:[Ee][+-]?\d+)?', token):
        return float(token)
    return token


def _parse_insert_values(source):
    rows = []
    index = 0
    while True:
        index = _skip_space_and_comments(source, index)
        if index >= len(source):
            break
        if source[index] != '(':
            raise ValueError('Unexpected token in assessment SQL VALUES list.')
        index += 1
        values = []
        token = []
        quoted = False
        while index < len(source):
            char = source[index]
            if quoted:
                if char == '\\' and index + 1 < len(source):
                    escaped = source[index + 1]
                    token.append({'n': '\n', 'r': '\r', 't': '\t', '0': '\0'}.get(escaped, escaped))
                    index += 2
                    continue
                if char == "'":
                    if index + 1 < len(source) and source[index + 1] == "'":
                        token.append("'")
                        index += 2
                        continue
                    quoted = False
                    index += 1
                    continue
                token.append(char)
                index += 1
                continue
            if char == "'":
                quoted = True
                index += 1
            elif char == ',':
                values.append(_parse_value(''.join(token)))
                token = []
                index += 1
            elif char == ')':
                values.append(_parse_value(''.join(token)))
                index += 1
                rows.append(values)
                break
            else:
                token.append(char)
                index += 1
        else:
            raise ValueError('Unterminated SQL VALUES row in assessment source.')
        if quoted:
            raise ValueError('Unterminated SQL string in assessment source.')
        index = _skip_space_and_comments(source, index)
        if index < len(source) and source[index] == ',':
            index += 1
        elif index < len(source):
            raise ValueError('Unexpected token after assessment SQL VALUES row.')
    return rows


def parse_mysql_inserts(sql_text):
    """Parse only literal INSERT rows from the archived source SQL; never execute SQL."""
    parsed = {}
    for match in _INSERT.finditer(sql_text):
        table = match.group(1).lower()
        columns = [column.strip().strip('`').lower() for column in match.group(2).split(',')]
        values = _parse_insert_values(match.group(3))
        if any(len(row) != len(columns) for row in values):
            raise ValueError(f'Column/value count mismatch in assessment source table {table}.')
        parsed.setdefault(table, []).extend(dict(zip(columns, row)) for row in values)
    return parsed


def _rows(parsed, name):
    if name not in parsed:
        raise ValueError(f'Required assessment source INSERT is missing: {name}.')
    return parsed[name]


def _technical(parsed):
    assessment_row = _rows(parsed, 'assessments')[0]
    categories = {row['id']: row for row in _rows(parsed, 'technical_categories')}
    topics = {row['id']: row for row in _rows(parsed, 'technical_topics')}
    question_rows = _rows(parsed, 'questions')
    option_rows = _rows(parsed, 'question_options')
    answers = {row['question_id']: row for row in _rows(parsed, 'question_answers')}
    options_by_question = {}
    for row in option_rows:
        options_by_question.setdefault(row['question_id'], []).append({
            'source_key': str(row['id']),
            'label': row['option_label'],
            'text': row['option_text'],
            'interpretation': None,
            'display_order': row['display_order'],
            'is_active': True,
        })
    scoring = _rows(parsed, 'scoring_config')[0]
    return {
        'kind': 'technical',
        'source_id': str(assessment_row['id']),
        'source_code': assessment_row['assessment_code'],
        'version': str(assessment_row['version_no']),
        'title': assessment_row['title'],
        'description': assessment_row['description'],
        'target_group': assessment_row['target_group'],
        'duration_seconds': int(assessment_row['duration_minutes']) * 60,
        'is_published': bool(assessment_row['is_published']),
        'dimensions': [
            {
                'source_key': str(row['id']),
                'code': row['category_code'],
                'name': row['category_name'],
                'description': row['description'],
                'display_order': row['id'],
            }
            for row in categories.values()
        ],
        'questions': [
            {
                'source_key': str(row['id']),
                'code': row['question_code'],
                'text': row['question_text'],
                'explores': None,
                'question_type': row.get('question_type', 'SINGLE_MCQ'),
                'difficulty': row['difficulty'],
                'category': categories[row['category_id']]['category_name'],
                'topic': topics[row['topic_id']]['topic_name'],
                'marks': float(row['marks']),
                'negative_marks': float(row['negative_marks']),
                'display_order': row['display_order'],
                'is_active': bool(row.get('is_active', True)),
                'options': sorted(options_by_question.get(row['id'], []), key=lambda option: option['display_order']),
                'answer_key': {
                    'option_source_key': str(answers[row['id']]['correct_option_id']),
                    'explanation': answers[row['id']]['explanation'],
                } if row['id'] in answers else None,
            }
            for row in question_rows
        ],
        'scoring': {
            'scoring_method': scoring['scoring_method'],
            'apply_negative_marking': bool(scoring['apply_negative_marking']),
            'allow_negative_total': bool(scoring['allow_negative_total']),
            'pass_percentage': float(scoring['pass_percentage']),
            'excellent_percentage': float(scoring['excellent_percentage']),
            'good_percentage': float(scoring['good_percentage']),
            'intermediate_percentage': float(scoring['intermediate_percentage']),
            'is_active': bool(scoring['is_active']),
        },
    }


def _behavioural(parsed):
    assessment_row = _rows(parsed, 'beh_assessments')[0]
    questions = _rows(parsed, 'beh_questions')
    interpretations = {
        row['option_id']: row['interpretation']
        for row in _rows(parsed, 'beh_option_interpretations')
    }
    options_by_question = {}
    for row in _rows(parsed, 'beh_answer_options'):
        options_by_question.setdefault(row['question_id'], []).append({
            'question_source_key': row['question_id'],
            'source_key': row['id'],
            'label': None,
            'text': row['option_text'],
            'interpretation': interpretations.get(row['id']),
            'display_order': row['order_number'],
            'is_active': True,
        })
    dimension_order = {row['id']: index for index, row in enumerate(_rows(parsed, 'beh_dimensions'), start=1)}
    option_by_key = {
        option['source_key']: option
        for options in options_by_question.values()
        for option in options
    }
    scores = [
        {
            'question_source_key': option_by_key[row['option_id']]['question_source_key'],
            'option_source_key': row['option_id'],
            'dimension_source_key': row['dimension_id'],
            'score': float(row['score']),
        }
        for row in _rows(parsed, 'beh_option_dimension_scores')
        if row['option_id'] in option_by_key and row['dimension_id'] in dimension_order
    ]
    scoring_rows = parsed.get('beh_scoring_config', [])
    scoring = scoring_rows[0] if scoring_rows else {
        'scoring_method': 'dimension_average',
        'min_score': 1,
        'max_score': 4,
        'normalization_scale': 100,
        'is_active': True,
    }
    bank = {
        'kind': 'behavioural',
        'source_id': str(assessment_row['id']),
        'source_code': None,
        'version': assessment_row['version'],
        'title': assessment_row['title'],
        'description': assessment_row['description'],
        'target_group': None,
        'duration_seconds': 20 * 60,
        'is_published': bool(assessment_row['is_published']),
        'dimensions': [
            {
                'source_key': str(row['id']),
                'code': str(row['id']),
                'name': row['name'],
                'description': row['description'],
                'display_order': dimension_order[row['id']],
            }
            for row in _rows(parsed, 'beh_dimensions')
        ],
        'questions': [
            {
                'source_key': row['id'],
                'code': row['id'],
                'text': row['question_text'],
                'explores': None,
                'question_type': row['question_type'],
                'difficulty': None,
                'category': 'Behavioural',
                'topic': '',
                'marks': 1.0,
                'negative_marks': 0.0,
                'display_order': row['order_number'],
                'is_active': bool(row.get('is_active', True)),
                'options': sorted(options_by_question.get(row['id'], []), key=lambda option: option['display_order']),
                'answer_key': None,
            }
            for row in questions
        ],
        'scoring': {
            'scoring_method': scoring['scoring_method'],
            'apply_negative_marking': None,
            'allow_negative_total': None,
            'pass_percentage': None,
            'excellent_percentage': None,
            'good_percentage': None,
            'intermediate_percentage': None,
            'min_score': float(scoring['min_score']),
            'max_score': float(scoring['max_score']),
            'normalization_scale': float(scoring['normalization_scale']),
            'is_active': bool(scoring['is_active']),
        },
        'option_dimension_scores': scores,
    }
    return bank


def _psychometric(parsed):
    assessment_row = _rows(parsed, 'psy_assessments')[0]
    options_by_question = {}
    for row in _rows(parsed, 'psy_answer_options'):
        options_by_question.setdefault(row['question_id'], []).append({
            'source_key': str(row['id']),
            'label': row['option_code'],
            'text': row['option_text'],
            'interpretation': row['interpretation'],
            'display_order': row['display_order'],
            'is_active': bool(row.get('is_active', True)),
        })
    dimensions = _rows(parsed, 'psy_dimensions')
    return {
        'kind': 'psychometric',
        'source_id': str(assessment_row['id']),
        'source_code': None,
        'version': assessment_row['version'],
        'title': assessment_row['assessment_name'],
        'description': assessment_row['description'],
        'target_group': None,
        'duration_seconds': 20 * 60,
        'is_published': bool(assessment_row['is_published']),
        'dimensions': [
            {
                'source_key': str(row['id']),
                'code': row['dimension_code'],
                'name': row['dimension_name'],
                'description': row['description'],
                'display_order': row['id'],
            }
            for row in dimensions
        ],
        'questions': [
            {
                'source_key': str(row['id']),
                'code': row['question_code'],
                'text': row['question_text'],
                'explores': row['explores'],
                'question_type': row['question_type'],
                'difficulty': None,
                'category': 'Psychometric',
                'topic': '',
                'marks': 1.0,
                'negative_marks': 0.0,
                'display_order': row['display_order'],
                'is_active': bool(row.get('is_active', True)),
                'options': sorted(options_by_question.get(row['id'], []), key=lambda option: option['display_order']),
                'answer_key': None,
            }
            for row in _rows(parsed, 'psy_questions')
        ],
        'scoring': None,
        'option_dimension_scores': [],
    }


def load_assessment_banks():
    """Convert the preserved original SQL INSERT data into portable seed records."""
    parsed = {
        kind: parse_mysql_inserts(path.read_text(encoding='utf-8'))
        for kind, path in SOURCE_FILES.items()
    }
    technical = _technical(parsed['technical'])
    behavioural = _behavioural(parsed['behavioural'])
    psychometric = _psychometric(parsed['psychometric'])
    return [technical, behavioural, psychometric]


def seed_assessment_banks(session):
    """Insert missing source banks without replacing any existing content or attempts."""
    from sqlalchemy import select

    from .assessment_models import (
        SpecialAssessment,
        SpecialAssessmentAnswerKey,
        SpecialAssessmentDimension,
        SpecialAssessmentOption,
        SpecialAssessmentOptionDimensionScore,
        SpecialAssessmentQuestion,
        SpecialAssessmentScoringConfig,
    )

    seeded = []
    for bank in load_assessment_banks():
        existing = session.scalar(
            select(SpecialAssessment.id).where(
                SpecialAssessment.kind == bank['kind'],
                SpecialAssessment.source_id == bank['source_id'],
            )
        )
        if existing:
            continue
        assessment = SpecialAssessment(
            kind=bank['kind'],
            source_id=bank['source_id'],
            source_code=bank['source_code'],
            version=bank['version'],
            title=bank['title'],
            description=bank['description'],
            target_group=bank['target_group'],
            duration_seconds=bank['duration_seconds'],
            is_published=bank['is_published'],
        )
        session.add(assessment)
        session.flush()

        dimensions = {}
        for item in bank['dimensions']:
            dimension = SpecialAssessmentDimension(
                assessment_id=assessment.id,
                source_key=item['source_key'],
                code=item['code'],
                name=item['name'],
                description=item['description'],
                display_order=item['display_order'],
            )
            session.add(dimension)
            session.flush()
            dimensions[item['source_key']] = dimension

        questions = {}
        options = {}
        for item in bank['questions']:
            question = SpecialAssessmentQuestion(
                assessment_id=assessment.id,
                source_key=item['source_key'],
                code=item['code'],
                text=item['text'],
                explores=item['explores'],
                question_type=item['question_type'],
                difficulty=item['difficulty'],
                category=item['category'],
                topic=item['topic'],
                marks=item['marks'],
                negative_marks=item['negative_marks'],
                display_order=item['display_order'],
                is_active=item['is_active'],
            )
            session.add(question)
            session.flush()
            questions[item['source_key']] = question
            for option_item in item['options']:
                option = SpecialAssessmentOption(
                    question_id=question.id,
                    source_key=option_item['source_key'],
                    label=option_item['label'],
                    text=option_item['text'],
                    interpretation=option_item['interpretation'],
                    display_order=option_item['display_order'],
                    is_active=option_item['is_active'],
                )
                session.add(option)
                session.flush()
                options[(item['source_key'], option_item['source_key'])] = option
            if item['answer_key']:
                key = item['answer_key']
                option = options.get((item['source_key'], key['option_source_key']))
                if option is None:
                    raise ValueError(f"Answer key references an unknown option in {bank['kind']} bank.")
                session.add(SpecialAssessmentAnswerKey(
                    question_id=question.id,
                    correct_option_id=option.id,
                    explanation=key['explanation'],
                ))

        scoring = bank['scoring']
        if scoring:
            session.add(SpecialAssessmentScoringConfig(
                assessment_id=assessment.id,
                **scoring,
            ))
        for item in bank.get('option_dimension_scores', []):
            option = options.get((item['question_source_key'], item['option_source_key']))
            dimension = dimensions.get(item['dimension_source_key'])
            if option is None or dimension is None:
                raise ValueError(f"Dimension mapping references unknown content in {bank['kind']} bank.")
            session.add(SpecialAssessmentOptionDimensionScore(
                option_id=option.id,
                dimension_id=dimension.id,
                score=item['score'],
            ))
        session.flush()
        seeded.append({
            'kind': bank['kind'],
            'assessment_id': assessment.id,
            'questions': len(questions),
            'options': sum(len(item['options']) for item in bank['questions']),
        })
    return seeded
