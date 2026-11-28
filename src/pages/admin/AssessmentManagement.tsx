import { useState } from 'react';
import type { FormEvent } from 'react';
import { Database, Pencil, Plus, Trash2 } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useResource } from '../../hooks/useWorkspace';
import { adminService } from '../../services/adminService';
import { assessmentService } from '../../services/assessmentService';
import { errorMessage } from '../../services/api';
import type { AdminQuestion, ImportedAssessment } from '../../types';
import { Badge, Card, DataTable, ErrorState, FormError, LoadingState, Modal, PageHeading, SaveButton } from '../../components/dashboard/Page';

function QuestionForm({
  question,
  isPreview,
  onClose,
  onSaved,
}: {
  question?: AdminQuestion;
  isPreview: boolean;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [text, setText] = useState(question?.text || '');
  const [options, setOptions] = useState(question?.options || ['', '', '', '']);
  const [correctIndex, setCorrectIndex] = useState(String(question?.correctIndex ?? 0));
  const [category, setCategory] = useState(question?.category || '');
  const [difficulty, setDifficulty] = useState(question?.difficulty || 'Basic');
  const [explanation, setExplanation] = useState(question?.explanation || '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      if (isPreview) throw new Error('Question-bank changes require the live Flask API.');
      const data = { text, options, correctIndex: Number(correctIndex), category, difficulty, explanation };
      if (question) await adminService.updateQuestion(question.id, data);
      else await adminService.addQuestion(data);
      onSaved();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title={question ? 'Edit question' : 'Add question'} onClose={onClose} wide>
      <form className="modal-form" onSubmit={(event) => void submit(event)}>
        <p className="form-description">These questions belong to the generic assessment bank; imported technical, behavioural, and psychometric source suites remain preserved separately.</p>
        <label className="form-field">Question text
          <textarea required maxLength={2000} rows={3} value={text} onChange={(event) => setText(event.target.value)} />
        </label>
        {options.map((option, index) => (
          <label className="form-field" key={index}>Option {index + 1}
            <input required maxLength={500} value={option} onChange={(event) => setOptions((current) => current.map((item, itemIndex) => itemIndex === index ? event.target.value : item))} />
          </label>
        ))}
        <div className="form-grid">
          <label className="form-field">Correct answer
            <select value={correctIndex} onChange={(event) => setCorrectIndex(event.target.value)}>
              {options.map((_, index) => <option key={index} value={index}>Option {index + 1}</option>)}
            </select>
          </label>
          <label className="form-field">Difficulty
            <select value={difficulty} onChange={(event) => setDifficulty(event.target.value)}>
              <option>Basic</option>
              <option>Intermediate</option>
              <option>Advanced</option>
            </select>
          </label>
        </div>
        <label className="form-field">Category
          <input required maxLength={100} value={category} onChange={(event) => setCategory(event.target.value)} />
        </label>
        <label className="form-field">Explanation (optional)
          <textarea maxLength={2000} rows={3} value={explanation} onChange={(event) => setExplanation(event.target.value)} />
        </label>
        <FormError message={error} />
        <div className="modal-actions">
          <button type="button" className="button button--secondary" onClick={onClose}>Cancel</button>
          <SaveButton loading={busy}>{question ? 'Save question' : 'Add question'}</SaveButton>
        </div>
      </form>
    </Modal>
  );
}

export default function AssessmentManagement() {
  const { isPreview } = useAuth();
  const imported = useResource<ImportedAssessment[]>('/admin/special-assessments', isPreview ? [] : null);
  const questions = useResource<AdminQuestion[]>('/admin/questions', isPreview ? [] : null);
  const [busyKey, setBusyKey] = useState('');
  const [error, setError] = useState('');
  const [editing, setEditing] = useState<AdminQuestion | 'new' | null>(null);
  const [deleting, setDeleting] = useState<AdminQuestion | null>(null);

  const toggle = async (item: ImportedAssessment) => {
    const key = `${item.kind}:${item.id}`;
    setBusyKey(key);
    setError('');
    try {
      if (isPreview) throw new Error('Publishing imported assessments requires the live Flask API.');
      await assessmentService.setImportedPublished(item.kind, item.id, !item.published);
      imported.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusyKey('');
    }
  };

  const removeQuestion = async () => {
    if (!deleting) return;
    setBusyKey(`question:${deleting.id}`);
    setError('');
    try {
      if (isPreview) throw new Error('Question-bank changes require the live Flask API.');
      await adminService.deleteQuestion(deleting.id);
      setDeleting(null);
      questions.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusyKey('');
    }
  };

  return (
    <>
      <PageHeading
        title="Assessment Management"
        description="Manage the generic question bank and control access to imported assessment suites."
      />
      <Card>
        <div className="card-heading">
          <div>
            <h2>Imported assessment visibility</h2>
            <p>Original questions and scoring data are preserved in the assessment database. Psychometric dimension scores are unavailable when source mappings are missing.</p>
          </div>
          <Badge tone="purple"><Database size={13} />SQLite assessment banks</Badge>
        </div>
        {imported.loading ? <LoadingState /> : imported.error ? <ErrorState message={imported.error} /> : imported.data?.length ? (
          <DataTable columns={['Assessment', 'Type', 'Questions', 'Submissions', 'Scoring', 'Visibility', 'Student access']} empty={false}>
            {imported.data.map((item) => (
              <tr key={`${item.kind}:${item.id}`}>
                <td><strong>{item.title}</strong></td>
                <td>{item.kind}</td>
                <td>{item.questionCount ?? '—'}</td>
                <td>{item.attemptCount ?? 0}</td>
                <td><Badge tone={item.scoringAvailable ? 'green' : 'neutral'}>{item.scoringAvailable ? 'Scored' : item.reflectionOnly ? 'Reflection only' : 'Not configured'}</Badge></td>
                <td><Badge tone={item.published ? 'green' : 'neutral'}>{item.published ? 'Published' : 'Draft'}</Badge></td>
                <td>
                  <button
                    type="button"
                    className={`button button--small ${item.published ? 'button--secondary' : 'button--primary'}`}
                    disabled={busyKey !== ''}
                    onClick={() => void toggle(item)}
                  >
                    {busyKey === `${item.kind}:${item.id}` ? 'Saving…' : item.published ? 'Unpublish' : 'Publish'}
                  </button>
                </td>
              </tr>
            ))}
          </DataTable>
        ) : (
          <p className="muted-note">No assessment banks are installed. Run the database migration and the assessment-bank import command.</p>
        )}
      </Card>

      <Card>
        <div className="card-heading">
          <div>
            <h2>Generic question bank</h2>
            <p>Maintain questions used by the generic assessment endpoints. Correct answers and explanations are visible only in this admin workspace.</p>
          </div>
          <button type="button" className="button button--primary" disabled={isPreview} onClick={() => setEditing('new')}><Plus size={15} />Add question</button>
        </div>
        {questions.loading ? <LoadingState /> : questions.error ? <ErrorState message={questions.error} /> : (
          <DataTable columns={['Question', 'Category', 'Difficulty', 'Actions']} empty={!questions.data?.length} caption="Generic assessment questions">
            {questions.data?.map((question) => (
              <tr key={question.id}>
                <td><strong>{question.text}</strong><div className="muted-note">Correct answer: {question.options[question.correctIndex]}</div></td>
                <td>{question.category}</td>
                <td>{question.difficulty}</td>
                <td><div className="table-actions">
                  <button type="button" className="icon-button" aria-label={`Edit question ${question.id}`} onClick={() => setEditing(question)}><Pencil size={15} /></button>
                  <button type="button" className="icon-button danger-icon" aria-label={`Delete question ${question.id}`} onClick={() => setDeleting(question)}><Trash2 size={15} /></button>
                </div></td>
              </tr>
            ))}
          </DataTable>
        )}
        <FormError message={error} />
      </Card>

      {editing && <QuestionForm
        question={editing === 'new' ? undefined : editing}
        isPreview={isPreview}
        onClose={() => setEditing(null)}
        onSaved={() => { setEditing(null); questions.reload(); }}
      />}
      {deleting && <Modal title="Delete this question?" onClose={() => setDeleting(null)}>
        <div className="modal-form">
          <p className="form-description">This removes the question from future generic assessments. Existing submitted results are preserved.</p>
          <div className="modal-actions">
            <button type="button" className="button button--secondary" onClick={() => setDeleting(null)}>Keep question</button>
            <button type="button" className="button button--danger" disabled={busyKey !== ''} onClick={() => void removeQuestion()}>{busyKey === `question:${deleting.id}` ? 'Deleting…' : 'Delete question'}</button>
          </div>
        </div>
      </Modal>}
    </>
  );
}
