import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, ArrowUpRight, BookOpen, CalendarDays, Check, Clock3, Download, FileText, Plus, Sparkles } from 'lucide-react';
import { useWorkspace } from '../../hooks/useWorkspace';
import { useAuth } from '../../context/AuthContext';
import { isBackendConfigured } from '../../services/api';

import { Badge, Card, EmptyState, ErrorState, LoadingState, NoBackend, PageHeading } from '../../components/dashboard/Page';
import { GlobalStatistics, PredictionSummary } from '../../components/dashboard/Statistics';
import { AttendanceChart, SemesterChart, StudyDistributionChart, SubjectChart } from '../../components/dashboard/Charts';
import { SubjectPerformanceSection } from '../../components/dashboard/SubjectPerformance';
import { SessionForm } from './StudyBehaviour';

function assessmentPath(category: string) {
  if (category === 'Psychometric') return '/student/psychometric-assessment';
  if (category === 'Behavioural') return '/student/behavioural-assessment';
  return '/student/technical-assessment';
}

export default function Dashboard() {
  const workspace = useWorkspace(); const { user, isPreview } = useAuth(); const [sessionOpen, setSessionOpen] = useState(false);
  const data = workspace.data; const upcoming = data?.upcomingAssessments || []; const recommendations = data?.recommendations || [];
  const openSession = () => { if (isPreview || isBackendConfigured) setSessionOpen(true); };
  return <>
    <PageHeading title={<>A little progress, every day <span className="heading-sparkle">✦</span></>} description={`Welcome back, ${user?.name.split(' ')[0] || data?.profile?.name.split(' ')[0] || 'Student'}! Here's your academic overview.`} actions={<><Link to="/student/reports" className="button button--secondary"><Download size={15} />View Reports</Link><button type="button" className="button button--primary" onClick={openSession}><Plus size={16} />Log Study Session</button></>} />
    {workspace.loading ? <LoadingState /> : workspace.error ? <ErrorState message={workspace.error} action={<button type="button" className="button button--secondary" onClick={workspace.reload}>Try again</button>} /> : <>
      {!isBackendConfigured && !isPreview && <NoBackend feature="Connect your Flask API to load your real profile, academic records, study sessions, and assessments." />}
      <GlobalStatistics data={data} />
      <SubjectPerformanceSection records={data?.academicRecords || []} />
      <div className="dashboard-two-column"><Card><div className="card-heading"><div><h2>Academic Progress</h2><p>Your semester-wise SGPA</p></div><Link to="/student/academic-performance" className="subtle-link">View details <ArrowUpRight size={14} /></Link></div>{data?.academicRecords.length ? <SemesterChart records={data.academicRecords} /> : <EmptyState title="No semester records yet" description="Your academic trend will appear here when records are available." />}</Card><Card><div className="card-heading"><div><h2>Study Time Distribution</h2><p>How you're spending your study hours</p></div><Clock3 size={18} className="muted-icon" /></div>{data?.studySessions.length ? <><StudyDistributionChart sessions={data.studySessions} /><div className="chart-legend-list">{Object.entries(data.studySessions.reduce<Record<string, number>>((totals, session) => ({ ...totals, [session.subject]: (totals[session.subject] || 0) + session.duration }), {})).slice(0, 6).map(([name], i) => <span key={name}><i style={{ background: ['#6366F1', '#93C5FD', '#6EE7B7', '#FDBA74', '#F9A8D4', '#A78BFA'][i] }} />{name}</span>)}</div></> : <EmptyState title="No study sessions yet" description="Log a session to start understanding your study habits." action={<button type="button" className="text-link" onClick={openSession}>Log your first session <Plus size={14} /></button>} />}</Card></div>
      <div className="dashboard-two-column"><Card><div className="card-heading"><div><h2>Attendance Overview</h2><p>Build a consistent academic routine</p></div><Badge tone="green">{data?.academicRecords.at(-1)?.attendance != null ? `${data.academicRecords.at(-1)?.attendance}%` : 'No data'}</Badge></div>{data?.academicRecords.length ? <AttendanceChart records={data.academicRecords} /> : <EmptyState title="Attendance records are not available" />}</Card><Card><div className="card-heading"><div><h2>Subject-wise Marks</h2><p>Recognize your strengths and opportunities</p></div><BookOpen size={18} className="muted-icon" /></div>{data?.academicRecords.length ? <SubjectChart records={[data.academicRecords.at(-1)!]} horizontal /> : <EmptyState title="Your subject results will appear here" />}</Card></div>
      <PredictionSummary data={data} />
      <div className="dashboard-two-column"><Card><div className="card-heading"><div><h2>Upcoming Assessments</h2><p>Plan ahead and give yourself time to prepare</p></div><Badge tone="blue">{upcoming.length} upcoming</Badge></div>{upcoming.length ? <div className="upcoming-list">{upcoming.slice(0, 3).map((assessment) => <Link key={assessment.id} to={assessmentPath(assessment.category)}><span className="upcoming-icon"><FileText size={20} /></span><div><strong>{assessment.title}</strong><span>{assessment.category} · {assessment.questionCount} questions</span></div><span className="upcoming-date"><CalendarDays size={13} />{assessment.dueAt ? new Date(assessment.dueAt).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) : 'No due date'}</span><ArrowUpRight size={15} /></Link>)}</div> : <EmptyState title="You're all caught up" description="Upcoming assessments will appear when your institution publishes them." icon={CalendarDays} />}</Card><Card className="improvement-preview-card"><div className="card-heading"><div><span className="eyebrow">YOUR NEXT BEST STEP</span><h2>A Personalized Path Forward</h2></div><Sparkles size={21} className="muted-icon" /></div>{recommendations.length ? <div className="improvement-preview-list">{recommendations.slice(0, 2).map((recommendation) => <div key={recommendation.id}><Badge tone={recommendation.priority === 'high' ? 'peach' : 'blue'}>{recommendation.priority} priority</Badge><h3>{recommendation.title}</h3><p>{recommendation.description}</p></div>)}</div> : <EmptyState title="Your guidance will appear here" description="Recommendations are based on your available academic and assessment records." />}<Link to="/student/improvement-recommendations" className="card-footer-link">View your improvement plan <ArrowRight size={14} /></Link></Card></div>
      <div className="data-footnote"><Check size={13} />{isPreview ? 'All values in this workspace are sample data for the frontend preview.' : 'Only your own verified academic records are shown. Missing information is never replaced with estimated student data.'}</div>
    </>}
    {sessionOpen && <SessionForm onClose={() => setSessionOpen(false)} onSaved={() => { setSessionOpen(false); workspace.reload(); }} subjects={data?.academicRecords.at(-1)?.subjects.map((s) => s.name) || []} />}
  </>;
}
