import { useState } from 'react';
import { Database } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useResource } from '../../hooks/useWorkspace';
import { assessmentService } from '../../services/assessmentService';
import { errorMessage } from '../../services/api';
import type { ImportedAssessment } from '../../types';
import { Badge, Card, DataTable, ErrorState, FormError, LoadingState, PageHeading } from '../../components/dashboard/Page';

export default function AssessmentManagement() {
  const { isPreview } = useAuth();
  const imported = useResource<ImportedAssessment[]>('/admin/special-assessments', isPreview ? [] : null);
  const [busyKey, setBusyKey] = useState('');
  const [error, setError] = useState('');

  const toggle = async (item: ImportedAssessment) => {
    const key = `${item.kind}:${item.id}`;
    setBusyKey(key);
    setError('');
    try {
      if (isPreview) {
        throw new Error('Publishing imported assessments requires the live Flask API.');
      }
      await assessmentService.setImportedPublished(item.kind, item.id, !item.published);
      imported.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusyKey('');
    }
  };

  return (
    <>
      <PageHeading
        title="Imported Assessment Suites"
        description="Review the preserved assessment banks and control student access."
      />
      <Card>
        <div className="card-heading">
          <div>
            <h2>Assessment visibility</h2>
            <p>Original questions and scoring data are stored in the local assessment database. Psychometric dimension scores are unavailable when source mappings are missing.</p>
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
        <FormError message={error} />
      </Card>
    </>
  );
}
