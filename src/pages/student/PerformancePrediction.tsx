import { useState } from 'react';
import type { FormEvent } from 'react';
import { Activity, BriefcaseBusiness, ChartNoAxesCombined, Database, GitCompareArrows, ShieldCheck, Sparkles, Target } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useResource, useWorkspace } from '../../hooks/useWorkspace';
import { errorMessage, isBackendConfigured } from '../../services/api';
import { predictionService } from '../../services/predictionService';
import { emptyModelInfo } from '../../data/preview';
import type { ModelInfo, Prediction } from '../../types';
import { Badge, Card, DataTable, EmptyState, ErrorState, FormError, LoadingState, PageHeading, ProgressBar, SectionTitle } from '../../components/dashboard/Page';
import { GradientStatCard } from '../../components/dashboard/Statistics';

const fields = [
  { key: 'class10marks', label: 'Class 10 marks (%)' },
  { key: 'class12marks', label: 'Class 12 marks (%)' },
  ...Array.from({ length: 8 }, (_, index) => ({ key: `sem${index + 1}`, label: `Semester ${index + 1} marks (%)` })),
  { key: 'techtest', label: 'Technical assessment (%)' },
  { key: 'behavioraltest', label: 'Behavioural assessment (%)' },
  { key: 'psycotest', label: 'Psychometric assessment (%)' },
];

export default function PerformancePrediction() {
  const { isPreview } = useAuth();
  const workspace = useWorkspace();
  const model = useResource<ModelInfo>('/predictions/model-metrics', isPreview ? emptyModelInfo : null);
  const history = useResource<Prediction[]>('/predictions/history', isPreview ? [] : null);
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [prediction, setPrediction] = useState<Prediction | null>(null);
  const info = model.data || emptyModelInfo;
  const predictions = history.data ?? [];
  const available = info.available && isBackendConfigured && !isPreview;
  const latest = workspace.data?.academicRecords.at(-1);
  const attendanceRisk = latest?.attendance != null && latest.attendance < 75;
  const backlogRisk = (latest?.activeBacklogs || 0) > 0;

  const generate = async (event: FormEvent) => {
    event.preventDefault();
    setError('');
    if (!available) {
      setError('Connect the trusted local placement model by setting MODEL_PATH in backend/.env.');
      return;
    }
    setBusy(true);
    try {
      const numericInputs = Object.fromEntries(
        fields.map(({ key }) => [key, Number(inputs[key])]),
      );
      const result = await predictionService.generate({ target: 'placed', inputs: numericInputs });
      setPrediction(result);
      history.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeading
        title="Placement Prediction"
        description="Explore a model-based placement estimate and supportive next steps—not labels or guarantees."
        actions={<Badge tone="purple"><ShieldCheck size={12} />{available ? info.selectedModel : 'Placement model'}</Badge>}
      />
      {model.loading || history.loading ? <LoadingState /> : model.error || history.error ? (
        <ErrorState message={model.error || history.error} />
      ) : (
        <>
          <div className="prediction-target-banner">
            <span><Target size={22} /></span>
            <div>
              <strong>Prediction target: placement outcome</strong>
              <p>Estimates describe the model’s placement label. They do not define your ability or your future.</p>
            </div>
            <Badge tone={available ? 'green' : 'blue'}>{available ? 'Model connected' : 'Model not connected'}</Badge>
          </div>
          {!available && (
            <div className="prediction-unavailable">
              <span className="prediction-unavailable-icon"><ChartNoAxesCombined size={30} /></span>
              <div>
                <h2>Connect your existing placement model.</h2>
                <p>The verified model contract uses 13 academic inputs and four derived features. The adapter accepts the trusted local pickle/joblib artifact without copying it into Git.</p>
                <p className="muted-note">Predictions and model metrics remain unavailable until the local artifact is configured and can be loaded.</p>
              </div>
            </div>
          )}
          {prediction && (
            <div className="prediction-generated">
              <div className="prediction-result-title">
                <span className="insight-icon"><Sparkles size={23} /></span>
                <div>
                  <span className="eyebrow">MODEL-BASED ESTIMATE</span>
                  <h2>Predicted outcome: {prediction.outcome}</h2>
                  <p>Generated {new Date(prediction.createdAt).toLocaleString()} · {prediction.modelVersion}</p>
                </div>
              </div>
              <div className="statistics-grid statistics-grid--three">
                <GradientStatCard
                  title="Placement probability"
                  value={prediction.placementProbability == null ? 'Not supported' : `${Math.round(prediction.placementProbability * 100)}%`}
                  icon={BriefcaseBusiness}
                  tone="green"
                  detail="Shown only when the model exposes class probabilities"
                />
                <GradientStatCard
                  title="Not-placed probability"
                  value={prediction.nonPlacementProbability == null ? 'Not supported' : `${Math.round(prediction.nonPlacementProbability * 100)}%`}
                  icon={ChartNoAxesCombined}
                  tone="peach"
                  detail="Shown only when the model exposes class probabilities"
                />
                <GradientStatCard
                  title="Calibration"
                  value={prediction.probabilitiesCalibrated ? 'Calibrated' : 'Not verified'}
                  icon={ShieldCheck}
                  tone="purple"
                  detail="Probability outputs are not presented as calibrated confidence"
                />
              </div>
              <p className="supportive-guidance">An estimate is an opportunity to plan support, not a judgment. Review your academic information with a mentor and focus on manageable next steps.</p>
            </div>
          )}
          <div className="prediction-grid">
            <Card className="prediction-input-card">
              <div className="card-heading">
                <div><h2>Academic Inputs</h2><p>Enter verified values matching the connected dataset</p></div>
                <Activity size={19} className="muted-icon" />
              </div>
              <form onSubmit={generate}>
                <div className="prediction-input-fields">
                  {fields.map((field) => (
                    <label className="form-field" key={field.key}>
                      {field.label}
                      <input
                        type="number"
                        disabled={!available}
                        required
                        min={0}
                        max={100}
                        step={0.01}
                        placeholder="0–100"
                        value={inputs[field.key] || ''}
                        onChange={(event) => setInputs((previous) => ({ ...previous, [field.key]: event.target.value }))}
                      />
                    </label>
                  ))}
                </div>
                <p className="field-hint">The model target is the verified dataset label “placed”. Semester marks must be supplied in order.</p>
                <FormError message={error} />
                <button type="submit" className="button button--primary" disabled={busy || !available}>
                  {busy ? 'Generating…' : 'Generate Prediction'}<Sparkles size={15} />
                </button>
              </form>
            </Card>
            <div className="prediction-side">
              <Card>
                <div className="card-heading"><h2>Academic Support</h2><Badge tone="blue">From your records</Badge></div>
                <div className="risk-factors">
                  <ProgressBar
                    label="Attendance"
                    value={latest?.attendance ?? null}
                    detail={attendanceRisk ? 'Discuss attendance barriers with your mentor.' : latest?.attendance == null ? 'Attendance data is not available.' : 'Based on your latest available record.'}
                    color={attendanceRisk ? 'peach' : 'blue'}
                  />
                  <ProgressBar
                    label="Active academic backlogs"
                    value={latest ? Math.min(100, latest.activeBacklogs * 25) : null}
                    detail={backlogRisk ? 'Ask your institution about available academic support.' : 'Based on your latest available record.'}
                    color={backlogRisk ? 'peach' : 'blue'}
                  />
                  <div className="risk-topic-note">
                    <strong>Review subject-level results</strong>
                    <p>Use your actual academic records to identify topics for revision. A prediction should never be the only basis for an academic decision.</p>
                  </div>
                </div>
              </Card>
              <Card className="prediction-model-note">
                <Database size={22} />
                <h3>Transparent model information</h3>
                <p>Metrics are displayed only when they are present in the connected artifact. Probabilities appear only when supported by the model.</p>
                <Badge tone="purple">{available ? info.selectedModel : 'No trained model connected'}</Badge>
              </Card>
            </div>
          </div>
          <Card>
            <div className="card-heading">
              <div><h2>Model Evaluation</h2><p>Genuine held-out evaluation results supplied by the connected artifact</p></div>
              <GitCompareArrows size={20} className="muted-icon" />
            </div>
            {info.available && info.metrics ? (
              <>
                <div className="model-metrics-grid">
                  {([['Accuracy', info.metrics.accuracy], ['Precision', info.metrics.precision], ['Recall', info.metrics.recall], ['F1-score', info.metrics.f1]] as const).map(([label, value]) => (
                    <div key={label}><span>{label}</span><strong>{Math.round(value * 100) / 100}</strong></div>
                  ))}
                </div>
                <div className="model-details-grid">
                  <div>
                    <h3>Confusion Matrix</h3>
                    <p>Rows: actual outcome · columns: predicted outcome</p>
                    <table className="confusion-matrix">
                      <thead><tr><th>Actual ↓ / predicted →</th><th>Not Placed (0)</th><th>Placed (1)</th></tr></thead>
                      <tbody>{info.metrics.confusionMatrix.map((row, i) => (
                        <tr key={i}><th>{i === 0 ? 'Not Placed (0)' : 'Placed (1)'}</th>{row.map((cell, j) => <td key={j}>{cell}</td>)}</tr>
                      ))}</tbody>
                    </table>
                  </div>
                  <div>
                    <h3>Model Details</h3>
                    <dl className="information-list">
                      <div><dt>Model version</dt><dd>{info.version}</dd></div>
                      <div><dt>Selected algorithm</dt><dd>{info.selectedModel}</dd></div>
                      <div><dt>Dataset records</dt><dd>{info.dataset?.rows ?? 'Not included'}</dd></div>
                      <div><dt>Features</dt><dd>{info.dataset?.features ?? (info.target === 'placed' ? '17' : 'Not provided')}</dd></div>
                      <div><dt>Train / validation / test</dt><dd>{info.dataset ? `${info.dataset.train} / ${info.dataset.validation} / ${info.dataset.test}` : 'Not included'}</dd></div>
                      <div><dt>Trained at</dt><dd>{info.trainedAt ? new Date(info.trainedAt).toLocaleDateString() : 'Not included'}</dd></div>
                    </dl>
                  </div>
                </div>
              </>
            ) : (
              <EmptyState title="No model evaluation is available" description="No evaluation scores are inferred from a model file. Genuine metrics are shown only when supplied by the artifact." icon={Database} />
            )}
          </Card>
          <Card>
            <SectionTitle title="Prediction History" description="Track model-based placement estimates over time" />
            <DataTable columns={['Date', 'Target', 'Outcome', 'Placement probability', 'Model']} empty={!predictions.length}>
              {predictions.slice().reverse().map((item) => (
                <tr key={item.id}>
                  <td>{new Date(item.createdAt).toLocaleDateString()}</td>
                  <td>Placement</td>
                  <td><Badge tone={item.outcome === 'Placed' ? 'green' : 'peach'}>{item.outcome}</Badge></td>
                  <td>{item.placementProbability == null ? 'Not available' : `${Math.round(item.placementProbability * 100)}%`}</td>
                  <td>{item.modelVersion}</td>
                </tr>
              ))}
            </DataTable>
          </Card>
        </>
      )}
    </>
  );
}
