import { useState, type FormEvent } from 'react';
import { Link, useLocation } from 'wouter';
import { ChevronRight, CircleAlert, Download, Headphones, Plus, ShieldCheck, Users } from 'lucide-react';
import { CartesianGrid, Cell, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, ApiError, clock, storedTimezone, useApi, when, type CallDetail, type CallSummary, type Me, type Stats, type User } from './api';
import { CallTable, FilterControls, noFilters, pollCalls, query, type Filters } from './calls';
import { ReportBody, TextTags } from './detail';
import { bi, errorText, t, type Lang } from './i18n';
import { Badge, Card, Empty, initials, Meta, PageHead, Waiting } from './ui';

const percent = (value: number | null | undefined) => (value == null ? '—' : `${value}%`);

export function Dashboard({ lang }: { lang: Lang }) {
  const [, navigate] = useLocation();
  const [filters, setFilters] = useState<Filters>(noFilters);
  const users = useApi<User[]>('/users');
  const { data: stats, error } = useApi<Stats>(`/stats${query(filters)}`, () => 15000);
  const head = <><PageHead title={t('dashboard', lang)} subtitle={t('overview', lang)} />
    <div className="toolbar"><FilterControls lang={lang} value={filters} onChange={setFilters} employees={users.data} />
      <button className="btn" onClick={() => setFilters(noFilters)}>{bi(lang, 'Clear', 'مسح')}</button>
      <Link className="btn btn-primary" href="/reports">{t('reports', lang)}</Link></div></>;
  if (!stats) return <>{head}<Waiting lang={lang} error={error} /></>;
  const total = stats.totalAnalyzed || 1;
  const pie = (['positive', 'neutral', 'negative'] as const).map((key, i) => ({ key, name: t(key, lang), value: stats.sentiment[key], color: ['#36b878', '#f2a23a', '#e34d59'][i] }));
  const trend = stats.trend.map((d) => ({ d: d.date.slice(5), satisfaction: d.satisfaction, qa: d.qa, negative: Math.round((100 * d.negative) / d.calls) }));
  const best = stats.agents.filter((a) => a.avgQa != null);
  const coaching = best.filter((a) => a.avgQa! < 75).reverse();
  return <>{head}
    <div className="kpi-grid">{[
      { label: 'customerSat', value: percent(stats.satisfaction), note: t('aiEstimate', lang), Icon: Users },
      { label: 'avgQa', value: percent(stats.avgQa), note: t('aiEstimate', lang), Icon: ShieldCheck },
      { label: 'analyzed', value: String(stats.totalAnalyzed), note: `${stats.totalUploaded} ${t('uploaded', lang)}`, Icon: Headphones },
      { label: 'criticalAlerts', value: String(stats.alertCount), note: t('callsWord', lang), Icon: CircleAlert },
    ].map((k) => <div className="card kpi" key={k.label} data-testid={`metric-${k.label}`}><div className="kpi-label">{t(k.label, lang)}</div><div className="kpi-value">{k.value}</div><div className="kpi-note muted">{k.note}</div><div className="kpi-icon"><k.Icon /></div></div>)}</div>
    <div className="dash-grid">
      <Card title={t('trend', lang)} className="dash-card">{trend.length ? <div className="card-body"><div className="trend-chart" dir="ltr"><ResponsiveContainer width="100%" height="100%"><LineChart data={trend} margin={{ top: 8, right: 7, left: -24, bottom: 0 }}><CartesianGrid stroke="#edf1f5" vertical={false} /><XAxis dataKey="d" tick={{ fontSize: 8, fill: '#8793a1' }} axisLine={false} tickLine={false} /><YAxis domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={{ fontSize: 8, fill: '#8793a1' }} axisLine={false} tickLine={false} /><Tooltip contentStyle={{ fontSize: 10, borderRadius: 5, borderColor: '#e4e9ef' }} /><Line dataKey="satisfaction" name={t('customerSat', lang)} stroke="#1672e8" strokeWidth={2} dot={{ r: 2 }} /><Line dataKey="qa" name={t('avgQa', lang)} stroke="#36b878" strokeWidth={2} dot={{ r: 2 }} /><Line dataKey="negative" name={t('negativeShare', lang)} stroke="#e34d59" strokeWidth={2} dot={{ r: 2 }} /></LineChart></ResponsiveContainer></div>
        <div className="chart-key">{[['#1672e8', 'customerSat'], ['#36b878', 'avgQa'], ['#e34d59', 'negativeShare']].map(([c, k]) => <span key={k}><i className="dot" style={{ background: c }} /> {t(k, lang)}</span>)}</div></div> : <Empty lang={lang} />}</Card>
      <Card title={t('sentimentMix', lang)} className="dash-card">{stats.totalAnalyzed ? <div className="sentiment-wrap"><div style={{ width: 125, height: 125 }}><ResponsiveContainer><PieChart><Pie data={pie} dataKey="value" innerRadius={39} outerRadius={58} paddingAngle={3} stroke="white" strokeWidth={2}>{pie.map((p) => <Cell key={p.key} fill={p.color} />)}</Pie><Tooltip /></PieChart></ResponsiveContainer></div><div className="sentiment-legend">{pie.map((p) => <div className="legend-line" key={p.key}><i className="dot" style={{ background: p.color }} />{p.name} <strong style={{ marginInlineStart: 3 }}>{Math.round((100 * p.value) / total)}%</strong></div>)}</div></div> : <Empty lang={lang} />}</Card>
      <Card title={t('topics', lang)} className="dash-card">{stats.topics.length ? <div className="word-cloud" data-testid="text-trending-topics">{stats.topics.map((w, i) => <span key={i}>{w[lang]}</span>)}</div> : <Empty lang={lang} />}</Card>
    </div>
    <div className="stats-grid">
      <Card title={t('emotionStats', lang)}><div className="card-body sentiment-bars">{stats.emotions.map((e) => <div className="sentiment-bar-row stat" key={e.label}><span>{t(e.label, lang)}</span><div className="sentiment-track"><div className="sentiment-fill" style={{ width: `${(100 * e.calls) / total}%`, background: '#1672e8' }} /></div><b>{e.calls} {t('callsWord', lang)} · {t('avgIntensity', lang)} {e.avgIntensity}</b></div>)}{!stats.emotions.length && <Empty lang={lang} />}</div></Card>
      <Card title={t('frequentComplaints', lang)}><div className="card-body alert-list">{stats.complaints.slice(0, 6).map((c) => <div className="alert-row" key={c.category}><span className="rank-num">{c.count}</span><span className="alert-text">{t(c.category, lang)}<small>{c.example[lang]} · <Link className="id-link" href={`/calls/${c.example.callId}`}>#{c.example.callId}</Link></small></span></div>)}{!stats.complaints.length && <Empty lang={lang} />}</div></Card>
    </div>
    <div className="dash-grid bottom">
      <Card title={t('topAgents', lang)} className="dash-card"><div className="card-body rank-list">{best.slice(0, 4).map((a, i) => <div className="rank-row" key={a.id}><span className="rank-num">{i + 1}</span><span className="agent-initial">{initials(a.name)}</span><span>{a.name}</span><span className="rank-score">{a.avgQa}%</span></div>)}{!best.length && <Empty lang={lang} />}</div></Card>
      <Card title={t('coachingList', lang)} className="dash-card" action={<button className="btn btn-ghost" onClick={() => navigate('/coaching')} data-testid="button-view-coaching">{t('viewAll', lang)} <ChevronRight size={12} /></button>}><div className="card-body coach-list">{coaching.slice(0, 4).map((a, i) => <div className="coach-row" key={a.id}><span style={{ color: '#e34d59', fontWeight: 700, width: 12 }}>{i + 1}</span><span className="agent-initial">{initials(a.name)}</span><span>{a.name}</span><span className="rank-score" style={{ color: '#e34d59' }}>{a.avgQa}%</span></div>)}{!coaching.length && <Empty lang={lang} />}</div></Card>
      <Card title={<>{t('criticalAlerts', lang)} <span style={{ color: '#e34d59' }}>({stats.alertCount})</span></>} className="dash-card" action={<button className="btn btn-ghost" onClick={() => navigate('/calls')} data-testid="button-alerts-view-all">{t('viewAll', lang)}</button>}><div className="card-body alert-list">{stats.alerts.slice(0, 4).map((a) => <Link className="alert-row" key={a.callId} href={`/calls/${a.callId}`}><span className="alert-mark">!</span><span className="alert-text">{a.kinds.map((k) => t(k, lang)).join(bi(lang, ', ', '، '))}<small>{t('callWord', lang)} <bdi>#{a.callId}</bdi> • <bdi>{a.agent}</bdi> • <bdi>{when(a.createdAt, lang)}</bdi></small></span></Link>)}{!stats.alerts.length && <Empty lang={lang} />}</div></Card>
    </div>
  </>;
}

export function Coaching({ lang, me }: { lang: Lang; me: Me }) {
  const { data, error } = useApi<CallSummary[]>('/calls', pollCalls);
  const rows = (data ?? []).filter((c) => c.coachingFlag || (c.score != null && c.score < 70));
  return <><PageHead title={t('coaching', lang)} subtitle={t('coachingQueue', lang)} />{data ? <Card><CallTable lang={lang} rows={rows} showAgent={me.role === 'supervisor'} /></Card> : <Waiting lang={lang} error={error} />}</>;
}

export function Reports({ lang, me }: { lang: Lang; me: Me }) {
  const calls = useApi<CallSummary[]>('/calls', pollCalls);
  const done = (calls.data ?? []).filter((c) => c.status === 'completed');
  const [selected, setSelected] = useState<number>();
  const id = done.some((c) => c.id === selected) ? selected : done[0]?.id;
  const { data: call, error } = useApi<CallDetail>(id ? `/calls/${id}` : null);
  const result = call?.result;
  return <>
    <PageHead title={t('reportsTitle', lang)} subtitle={t('reportsSub', lang)}>
      {done.length > 0 && <select className="select" value={id} onChange={(e) => setSelected(Number(e.target.value))} aria-label={t('selectCall', lang)} data-testid="select-report-call">{done.map((c) => <option key={c.id} value={c.id}>#{c.id} · {me.role === 'supervisor' ? `${c.agent} · ` : ''}{when(c.createdAt, lang)}</option>)}</select>}
      {result && <a className="btn btn-primary" href={`/api/calls/${id}/report.pdf?lang=${lang}`} data-testid="button-export-pdf"><Download />{t('exportPdf', lang)}</a>}
    </PageHead>
    {!calls.data ? <Waiting lang={lang} error={calls.error} /> : !done.length ? <Card><Empty lang={lang} /></Card> : !result ? <Waiting lang={lang} error={error} /> :
      <div className="report-grid">
        <Card title={t('callQuality', lang)}><div className="report-card">
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}><div><strong style={{ fontSize: 12 }}>{t('callWord', lang)} #{call.id}</strong><div style={{ fontSize: 9, color: '#83909e', marginTop: 5 }}>{when(call.createdAt, lang)}</div></div><div style={{ textAlign: 'center' }}><div className="score-ring" style={{ width: 61, height: 61, borderWidth: 5, marginBottom: 2 }}><strong style={{ fontSize: 15 }}>{percent(result.metrics.qa_score)}</strong></div><small>{t('aiEstimate', lang)}</small></div></div>
          <div className="report-meta"><Meta label={t('agent', lang)} value={call.agent} /><Meta label={t('duration', lang)} value={clock(call.duration)} /><Meta label={t('sentiment', lang)} value={<Badge value={call.sentiment!} lang={lang} />} /><Meta label={t('intent', lang)} value={result.report.intent[lang]} /><Meta label={t('outcome', lang)} value={<Badge value={call.outcome!} lang={lang} />} /></div>
          <ReportBody lang={lang} result={result} />
        </div></Card>
        <Card title={t('sentences', lang)}><div className="report-card">
          {result.segments.map((s) => <div className="excerpt" key={s.id} style={s.role === 'agent' ? { background: '#eaf6ef' } : undefined}><strong>{t(s.role === 'agent' ? 'agentSpeaker' : s.role === 'customer' ? 'customer' : 'unknownSpeaker', lang)} · {clock(s.start)}</strong><div dir="rtl">{s.text}</div><TextTags segment={s} lang={lang} /></div>)}
          <div className="report-section"><h3>{t('recommendations', lang)}</h3>{result.report.recommendations.map((r, i) => <p key={i}>• {r[lang]}</p>)}</div>
          <p><Link className="id-link" href={`/calls/${call.id}`}>{t('callDetails', lang)}</Link></p>
        </div></Card>
      </div>}
  </>;
}

export function Agents({ lang, me, notify }: { lang: Lang; me: Me; notify: (m: string) => void }) {
  const users = useApi<User[]>('/users');
  const stats = useApi<Stats>('/stats');
  const [modal, setModal] = useState<'new' | User | null>(null);
  const toggle = async (u: User) => { try { await api(`/users/${u.id}`, 'PATCH', { active: !u.active }); } catch (e) { notify(errorText((e as ApiError).code, lang)); } users.reload(); };
  if (!users.data) return <Waiting lang={lang} error={users.error} />;
  return <>
    <PageHead title={t('agents', lang)} subtitle={bi(lang, 'Review agent performance and coaching trends', 'مراجعة أداء الموظفين واتجاهات التدريب')}><button className="btn btn-primary" onClick={() => setModal('new')} data-testid="button-add-user"><Plus />{t('addUser', lang)}</button></PageHead>
    <Card title={t('topAgents', lang)} className="analysis-card"><div className="table-wrap"><table className="data-table"><thead><tr>{['agent', 'totalCallsCol', 'avgQaCol', 'customerSat', 'negativeShare', 'criticalAlerts'].map((k) => <th key={k}>{t(k, lang)}</th>)}</tr></thead><tbody>
      {stats.data?.agents.map((a) => <tr key={a.id} data-testid={`row-agent-${a.id}`}><td>{a.name}</td><td>{a.calls}</td><td>{percent(a.avgQa)}</td><td>{percent(a.satisfaction)}</td><td>{a.negative}</td><td>{a.alerts}</td></tr>)}
      {!stats.data?.agents.length && <tr><td colSpan={6} className="empty-note">{t('noData', lang)}</td></tr>}
    </tbody></table></div></Card>
    <Card title={t('team', lang)} className="analysis-card"><div className="table-wrap"><table className="data-table"><thead><tr>{['name', 'username', 'role', 'status', 'actions'].map((k) => <th key={k}>{t(k, lang)}</th>)}</tr></thead><tbody>
      {users.data.map((u) => <tr key={u.id}><td>{u.name}</td><td dir="ltr">{u.username}</td><td>{t(u.role, lang)}</td><td><Badge value={u.active ? 'active' : 'disabled'} lang={lang} /></td><td><div className="row-actions"><button className="btn" onClick={() => setModal(u)}>{t('resetPassword', lang)}</button>{u.id !== me.id && <button className="btn" onClick={() => void toggle(u)}>{t(u.active ? 'disable' : 'enable', lang)}</button>}</div></td></tr>)}
    </tbody></table></div></Card>
    {modal && <UserModal lang={lang} user={modal === 'new' ? null : modal} close={() => setModal(null)} done={() => { setModal(null); notify(t('saved', lang)); users.reload(); }} />}
  </>;
}

function UserModal({ lang, user, close, done }: { lang: Lang; user: User | null; close: () => void; done: () => void }) {
  const [form, setForm] = useState({ name: '', username: '', role: 'employee', password: '' });
  const [error, setError] = useState('');
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try { await (user ? api(`/users/${user.id}`, 'PATCH', { password: form.password }) : api('/users', 'POST', form)); done(); } catch (err) { setError((err as ApiError).code); }
  };
  const field = (key: 'name' | 'username' | 'password', label: string, type = 'text') => <div className="form-field"><label>{t(label, lang)}</label><input required type={type} autoComplete={type === 'password' ? 'new-password' : 'off'} value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} data-testid={`input-user-${key}`} /></div>;
  return <div className="modal-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) close(); }}><form className="modal" role="dialog" aria-modal="true" onSubmit={submit}>
    <h3>{user ? `${t('resetPassword', lang)} — ${user.name}` : t('addUser', lang)}</h3>
    {!user && <>{field('name', 'name')}{field('username', 'username')}<div className="form-field"><label>{t('role', lang)}</label><select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}><option value="employee">{t('employee', lang)}</option><option value="supervisor">{t('supervisor', lang)}</option></select></div></>}
    {field('password', 'newPassword', 'password')}
    {error && <p className="row-error">{error.includes(' ') ? error : errorText(error, lang)}</p>}
    <div className="modal-actions"><button type="button" className="btn" onClick={close}>{t('cancel', lang)}</button><button className="btn btn-primary" data-testid="button-save-user">{t('save', lang)}</button></div>
  </form></div>;
}

export function SettingsPage({ lang, setLang, me, signOut, notify }: { lang: Lang; setLang: (l: Lang) => void; me: Me; signOut: () => void; notify: (m: string) => void }) {
  const [zone, setZone] = useState(storedTimezone(me.timezone));
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const change = async (e: FormEvent) => {
    e.preventDefault();
    try { await api('/auth/password', 'POST', { current, new: next }); notify(t('saved', lang)); signOut(); } catch (err) { notify(errorText((err as ApiError).code, lang)); }
  };
  const saveZone = (value: string) => { setZone(value); try { localStorage.setItem('selah-timezone', value); } catch { /* preference only */ } };
  return <><PageHead title={t('settings', lang)} subtitle={bi(lang, 'Manage your workspace preferences', 'إدارة تفضيلات مساحة العمل')} />
    <Card title={t('languagePrefs', lang)}><div className="card-body" style={{ maxWidth: 500 }}><div className="form-field"><label>{t('interfaceLanguage', lang)}</label><select className="select" value={lang} onChange={(e) => setLang(e.target.value as Lang)} data-testid="select-settings-language"><option value="en">English</option><option value="ar">العربية</option></select></div><div className="form-field"><label>{t('timezone', lang)}</label><select className="select" value={zone} onChange={(e) => saveZone(e.target.value)} data-testid="select-timezone"><option value="Asia/Riyadh">Asia / Riyadh (UTC+3)</option><option value="UTC">UTC</option></select></div><p style={{ fontSize: 10, color: '#7a8795' }}>SELAH · Analytics workspace v2.6</p></div></Card>
    <Card title={t('account', lang)} className="analysis-card"><form className="card-body" style={{ maxWidth: 500 }} onSubmit={change}>
      <div className="form-field"><label>{t('currentPassword', lang)}</label><input type="password" autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} /></div>
      <div className="form-field"><label>{t('newPassword', lang)}</label><input type="password" autoComplete="new-password" required minLength={10} value={next} onChange={(e) => setNext(e.target.value)} /></div>
      <div style={{ display: 'flex', gap: 7 }}><button className="btn btn-primary">{t('changePassword', lang)}</button><button type="button" className="btn btn-danger" onClick={signOut}>{t('signOut', lang)}</button></div>
    </form></Card></>;
}
