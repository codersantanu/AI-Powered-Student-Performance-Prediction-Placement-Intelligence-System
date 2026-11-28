"""Optionally train a placement model from a verified, user-provided CSV.

The CSV must contain the 13 placement inputs and the verified binary `placed`
label. If `student_id` exists, all partitions are made by student group.
"""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import GroupShuffleSplit, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier

from .ml import FEATURE_NAMES, RAW_FEATURES, TARGET


def engineer_features(frame):
    result = frame.copy()
    semesters = result[[f'sem{i}' for i in range(1, 9)]]
    x_values = np.arange(1, 9, dtype=float)
    centered_x = x_values - x_values.mean()
    denominator = float((centered_x ** 2).sum())

    def slope(row):
        values = row.to_numpy(dtype=float)
        if not np.isfinite(values).all():
            return np.nan
        return float(centered_x @ (values - values.mean()) / denominator)

    result['cgpa_std'] = semesters.std(axis=1, ddof=1)
    result['academic_slope'] = semesters.apply(slope, axis=1)
    result['schooling_avg'] = (result['class10marks'] + result['class12marks']) / 2
    result['tech_to_behavioral_ratio'] = result['techtest'] / (result['behavioraltest'] + 1e-5)
    return result


def split_dataset(frame):
    groups = frame['student_id'] if 'student_id' in frame.columns else None
    if groups is None:
        train_validation, test = train_test_split(
            frame, test_size=0.2, random_state=42, stratify=frame[TARGET],
        )
        train, validation = train_test_split(
            train_validation, test_size=0.25, random_state=42,
            stratify=train_validation[TARGET],
        )
    else:
        if groups.isna().any() or groups.astype(str).str.strip().eq('').any():
            raise SystemExit('student_id must be present for every row when group splitting is enabled.')
        if groups.nunique() < 5:
            raise SystemExit('At least five distinct student_id groups are required for grouped splits.')

        outer = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
        train_validation_index, test_index = next(outer.split(frame, groups=groups))
        train_validation = frame.iloc[train_validation_index]
        test = frame.iloc[test_index]

        inner = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=43)
        train_index, validation_index = next(inner.split(
            train_validation,
            groups=train_validation['student_id'],
        ))
        train = train_validation.iloc[train_index]
        validation = train_validation.iloc[validation_index]

        partitions = [set(part['student_id']) for part in (train, validation, test)]
        if any(partitions[i] & partitions[j] for i in range(3) for j in range(i + 1, 3)):
            raise SystemExit('Student leakage detected across training, validation and test partitions.')

    for name, partition in (('training', train), ('validation', validation), ('test', test)):
        if set(partition[TARGET]) != {0, 1}:
            raise SystemExit(f'The {name} partition must contain both verified placement classes.')
    return train, validation, test


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path, help='Verified placement dataset CSV path')
    parser.add_argument('output', type=Path, help='Output model artifact path')
    args = parser.parse_args()

    frame = pd.read_csv(args.csv)
    required = RAW_FEATURES + [TARGET]
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise SystemExit(f'Missing required dataset columns: {", ".join(missing)}')

    for column in RAW_FEATURES:
        values = pd.to_numeric(frame[column], errors='coerce')
        invalid = frame[column].notna() & values.isna()
        if invalid.any():
            raise SystemExit(f'{column} must contain numeric values or blanks.')
        frame[column] = values

    labels = pd.to_numeric(frame[TARGET], errors='coerce')
    if labels.isna().any() or not set(labels.unique()).issubset({0, 1}):
        raise SystemExit('placed must contain only verified binary outcomes 0 and 1.')
    frame[TARGET] = labels.astype(int)
    if len(frame) < 20 or frame[TARGET].nunique() != 2:
        raise SystemExit('At least 20 real labeled rows from both placement classes are required.')

    featured = engineer_features(frame)
    train, validation, test = split_dataset(featured)
    candidates = {
        'Decision Tree': DecisionTreeClassifier(
            max_depth=6, min_samples_leaf=3, class_weight='balanced', random_state=42,
        ),
        'Random Forest': RandomForestClassifier(
            n_estimators=200, max_depth=10, min_samples_leaf=3,
            class_weight='balanced', random_state=42, n_jobs=-1,
        ),
    }

    validation_scores = {}
    for name, estimator in candidates.items():
        pipeline = Pipeline([
            ('preprocess', ColumnTransformer([
                ('numeric', SimpleImputer(strategy='median'), FEATURE_NAMES),
            ])),
            ('model', estimator),
        ])
        pipeline.fit(train[FEATURE_NAMES], train[TARGET])
        validation_scores[name] = f1_score(
            validation[TARGET], pipeline.predict(validation[FEATURE_NAMES]), zero_division=0,
        )

    selected_name = max(validation_scores, key=validation_scores.get)
    final_model = Pipeline([
        ('preprocess', ColumnTransformer([
            ('numeric', SimpleImputer(strategy='median'), FEATURE_NAMES),
        ])),
        ('model', candidates[selected_name]),
    ])
    train_validation = pd.concat([train, validation])
    final_model.fit(train_validation[FEATURE_NAMES], train_validation[TARGET])
    predicted = final_model.predict(test[FEATURE_NAMES])

    metrics = {
        'accuracy': float(accuracy_score(test[TARGET], predicted)),
        'precision': float(precision_score(test[TARGET], predicted, zero_division=0)),
        'recall': float(recall_score(test[TARGET], predicted, zero_division=0)),
        'f1': float(f1_score(test[TARGET], predicted, zero_division=0)),
        'confusionMatrix': confusion_matrix(test[TARGET], predicted, labels=[0, 1]).tolist(),
        'report': classification_report(
            test[TARGET], predicted, labels=[0, 1],
            target_names=['Not Placed', 'Placed'], zero_division=0, output_dict=True,
        ),
    }
    artifact = {
        'model': final_model,
        'selectedModel': selected_name,
        'feature_names': FEATURE_NAMES,
        'target': TARGET,
        'metrics': metrics,
        'dataset': {
            'rows': len(frame),
            'features': len(FEATURE_NAMES),
            'train': len(train),
            'validation': len(validation),
            'test': len(test),
            'modelFitRows': len(train_validation),
            'splitStrategy': 'student-grouped' if 'student_id' in frame else 'stratified-random-no-student-id',
        },
        'version': hashlib.sha256(args.csv.read_bytes()).hexdigest()[:12],
        'calibrated': False,
        'trainedAt': datetime.now(timezone.utc).isoformat(),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, args.output)
    print(json.dumps({
        'selectedModel': selected_name,
        'metrics': metrics,
        'output': str(args.output),
    }, indent=2))


if __name__ == '__main__':
    main()
