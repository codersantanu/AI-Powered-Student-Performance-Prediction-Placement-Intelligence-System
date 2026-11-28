import hashlib
import os
from pathlib import Path
from threading import Lock

import joblib

RAW_FEATURES = [
    'class10marks', 'class12marks',
    'sem1', 'sem2', 'sem3', 'sem4', 'sem5', 'sem6', 'sem7', 'sem8',
    'techtest', 'behavioraltest', 'psycotest',
]
FEATURE_NAMES = RAW_FEATURES + [
    'cgpa_std', 'academic_slope', 'schooling_avg', 'tech_to_behavioral_ratio',
]
TARGET = 'placed'

MODEL_PATH = os.getenv('MODEL_PATH', 'backend/artifacts/studentiq_model.pkl')
_lock = Lock()
_model = None
_model_mtime = None
_model_path = None


def _normalise_artifact(artifact, path):
    if isinstance(artifact, dict) and 'model' in artifact:
        model = artifact['model']
        feature_names = artifact.get('feature_names')
        target = artifact.get('target')
        metadata = artifact
    else:
        model = artifact
        feature_names = getattr(model, 'feature_names_in_', None)
        target = TARGET
        metadata = {}

    if not hasattr(model, 'predict') or feature_names is None:
        raise ValueError('The model must expose predict() and its fitted feature names.')
    feature_names = [str(name) for name in feature_names]
    if feature_names != FEATURE_NAMES:
        raise ValueError('The model feature names or ordering do not match the verified placement model contract.')
    if target != TARGET:
        raise ValueError(f'The supplied model target must be {TARGET!r}; got {target!r}.')

    classes = list(getattr(model, 'classes_', []))
    if not classes or set(classes) != {0, 1}:
        raise ValueError('The placement model must expose the verified binary classes 0 (Not Placed) and 1 (Placed).')

    version = str(metadata.get('version') or hashlib.sha256(path.read_bytes()).hexdigest()[:12])
    return {
        'model': model,
        'feature_names': feature_names,
        'target': TARGET,
        'selectedModel': str(metadata.get('selectedModel') or type(model).__name__),
        'metrics': metadata.get('metrics'),
        'dataset': metadata.get('dataset'),
        'version': version,
        'calibrated': bool(metadata.get('calibrated', False)),
        'trainedAt': str(metadata.get('trainedAt') or ''),
    }


def load_model():
    """Load a trusted local scikit-learn pickle/joblib artifact on demand."""
    global _model, _model_mtime, _model_path
    path = Path(os.getenv('MODEL_PATH', MODEL_PATH)).expanduser()
    if not path.is_file():
        return None
    mtime = path.stat().st_mtime_ns
    resolved_path = path.resolve()
    with _lock:
        if _model is None or _model_mtime != mtime or _model_path != resolved_path:
            # Pickle-based model formats can execute code; MODEL_PATH must point
            # only to an artifact the local operator trusts.
            _model = _normalise_artifact(joblib.load(path), path)
            _model_mtime = mtime
            _model_path = resolved_path
        return _model


def model_info():
    artifact = load_model()
    if not artifact:
        return {
            'available': False,
            'selectedModel': 'Not connected',
            'target': TARGET,
            'version': '',
            'metrics': None,
            'dataset': None,
            'calibrated': False,
            'trainedAt': '',
        }
    return {
        'available': True,
        'selectedModel': artifact['selectedModel'],
        'target': artifact['target'],
        'version': artifact['version'],
        'metrics': artifact['metrics'],
        'dataset': artifact['dataset'],
        'calibrated': artifact['calibrated'],
        'trainedAt': artifact['trainedAt'],
    }


def build_feature_frame(inputs, feature_names=FEATURE_NAMES):
    import pandas as pd

    semesters = [float(inputs[f'sem{i}']) for i in range(1, 9)]
    mean = sum(semesters) / len(semesters)
    cgpa_std = (sum((value - mean) ** 2 for value in semesters) / (len(semesters) - 1)) ** 0.5
    x_values = range(1, 9)
    x_mean = sum(x_values) / len(semesters)
    academic_slope = sum(
        (x - x_mean) * (value - mean) for x, value in zip(x_values, semesters)
    ) / sum((x - x_mean) ** 2 for x in x_values)
    features = {
        **inputs,
        'cgpa_std': cgpa_std,
        'academic_slope': academic_slope,
        'schooling_avg': (inputs['class10marks'] + inputs['class12marks']) / 2,
        'tech_to_behavioral_ratio': inputs['techtest'] / (inputs['behavioraltest'] + 1e-5),
    }
    return pd.DataFrame([[features[name] for name in feature_names]], columns=feature_names)


def predict(inputs):
    artifact = load_model()
    if not artifact:
        raise ValueError('A trusted placement model is not connected. Set MODEL_PATH to the local model artifact.')

    model = artifact['model']
    frame = build_feature_frame(inputs, artifact['feature_names'])
    predicted_class = model.predict(frame)[0]
    if predicted_class not in (0, 1):
        raise ValueError('The connected model returned an unsupported placement class.')

    probabilities = None
    if hasattr(model, 'predict_proba'):
        values = model.predict_proba(frame)[0]
        classes = list(model.classes_)
        probabilities = {
            'notPlaced': float(values[classes.index(0)]),
            'placed': float(values[classes.index(1)]),
        }

    return {
        'outcome': 'Placed' if int(predicted_class) == 1 else 'Not Placed',
        'placementProbability': probabilities['placed'] if probabilities else None,
        'nonPlacementProbability': probabilities['notPlaced'] if probabilities else None,
        'confidence': None,
        'probabilitiesCalibrated': artifact['calibrated'],
        'riskFactors': [],
        'modelVersion': artifact['version'],
    }
