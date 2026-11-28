import math

import pandas as pd
import pytest

from backend.ml import FEATURE_NAMES, _normalise_artifact, build_feature_frame
from backend.train_model import split_dataset


def test_placement_feature_engineering_matches_training_formulas():
    inputs = {
        'class10marks': 70,
        'class12marks': 90,
        **{f'sem{i}': 50 + 5 * i for i in range(1, 9)},
        'techtest': 60,
        'behavioraltest': 40,
        'psycotest': 80,
    }

    frame = build_feature_frame(inputs)

    assert list(frame.columns) == FEATURE_NAMES
    assert frame.loc[0, 'cgpa_std'] == pytest.approx(math.sqrt(150))
    assert frame.loc[0, 'academic_slope'] == pytest.approx(5)
    assert frame.loc[0, 'schooling_avg'] == pytest.approx(80)
    assert frame.loc[0, 'tech_to_behavioral_ratio'] == pytest.approx(60 / (40 + 1e-5))


def test_model_adapter_requires_exact_verified_feature_order(tmp_path):
    class Model:
        feature_names_in_ = FEATURE_NAMES
        classes_ = [0, 1]

        def predict(self, frame):
            return [1]

    artifact_path = tmp_path / 'trusted-model.pkl'
    artifact_path.write_bytes(b'test-only')

    artifact = _normalise_artifact(Model(), artifact_path)
    assert artifact['target'] == 'placed'
    assert artifact['feature_names'] == FEATURE_NAMES
    assert artifact['metrics'] is None

    Model.feature_names_in_ = list(reversed(FEATURE_NAMES))
    with pytest.raises(ValueError, match='feature names or ordering'):
        _normalise_artifact(Model(), artifact_path)


def test_group_splits_keep_each_student_in_exactly_one_partition():
    rows = [
        {'student_id': f'test-student-{student}', 'placed': student % 2}
        for student in range(40)
        for _ in range(2)
    ]
    train, validation, test = split_dataset(pd.DataFrame(rows))
    groups = [set(part['student_id']) for part in (train, validation, test)]

    assert all(groups[i].isdisjoint(groups[j]) for i in range(3) for j in range(i + 1, 3))
    assert all(set(part['placed']) == {0, 1} for part in (train, validation, test))
