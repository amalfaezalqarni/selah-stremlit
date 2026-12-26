import { useRef, useState, type ChangeEvent, type DragEvent } from 'react';
import { Link } from 'wouter';
import { ChevronLeft, ChevronRight, CloudUpload, Download, FileAudio, Filter, MoreHorizontal, Play, Search, Trash2 } from 'lucide-react';
import { api, ApiError, pending, useApi, when, type CallSummary, type Me, type User } from './api';
import { bi, errorText, t, type Lang } from './i18n';
import { Badge, Card, PageHead, Waiting } from './ui';

export const EMOTIONS = ['anger', 'frustration', 'annoyance', 'sadness', 'disappointment', 'anxiety', 'fear', 'confusion', 'dissatisfaction', 'happiness', 'satisfaction', 'joy', 'gratitude', 'neutrality'];
export type Filters = { date_from: string; date_to: string; employee: string; emotion: string };
export const noFilters: Filters = { date_from: '', date_to: '', employee: '', emotion: '' };
export const query = (filters: Filters) => {
  const params = new URLSearchParams(Object.entries(filters).filter(([, v]) => v)).toString();
  return params ? `?${params}` : '';
};
export const pollCalls = (rows: CallSummary[]) => (rows.some((c) => pending(c.status)) ? 3000 : false);

export function FilterControls({ lang, value, onChange, employees }: { lang: Lang; value: Filters; onChange: (f: Filters) => void; employees?: User[] }) {
  const set = (key: keyof Filters) => (e: ChangeEvent<HTMLInputElement | HTMLSelectElement>) => onChange({ ...value, [key]: e.target.value });
  return <>
    <label className="date-filter">{t('from', lang)}<input type="date" className="select" value={value.date_from} onChange={set('date_from')} data-testid="input-date-from" /></label>
    <label className="date-filter">{t('to', lang)}<input type="date" className="select" value={value.date_to} onChange={set('date_to')} data-testid="input-date-to" /></label>
    {employees && <select className="select" value={value.employee} onChange={set('employee')} aria-label={t('agent', lang)} data-testid="select-agent"><option value="">{t('selectAll', lang)}</option>{employees.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</select>}
    <select className="select" value={value.emotion} onChange={set('emotion')} aria-label={t('emotion', lang)} data-testid="select-emotion"><option value="">{t('allEmotions', lang)}</option>{EMOTIONS.map((e) => <option key={e} value={e}>{t(e, lang)}</option>)}</select>
  </>;
}

type Common = { lang: Lang; me: Me; notify: (message: string) => void };

export function AudioUpload({ lang, me, notify }: Common) {
  const ref = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [owner, setOwner] = useState('');
  const supervisor = me.role === 'supervisor';
  const users = useApi<User[]>(supervisor ? '/users' : null);
  const { data, error, reload } = useApi<CallSummary[]>('/calls', pollCalls);

  const fail = (e: unknown) => notify(errorText((e as ApiError).code, lang));
  const upload = async (files: FileList | null) => {
    if (!files) return;
    setBusy(true);
    for (const file of Array.from(files)) {
      if (!/\.(wav|mp3|m4a)$/i.test(file.name)) { notify(t('dropError', lang)); continue; }
      const form = new FormData();
      form.append('file', file);
      if (owner) form.append('owner_id', owner);
      try { await api('/calls', 'POST', form); notify(bi(lang, 'File uploaded. Press “Start analysis”.', 'تم رفع الملف. اضغط «بدء التحليل».')); } catch (e) { fail(e); }
    }
    setBusy(false);
    if (ref.current) ref.current.value = '';
    reload();
  };
  const start = async (id: number) => { try { await api(`/calls/${id}/analyze`, 'POST', {}); } catch (e) { fail(e); } reload(); };
  const remove = async (row: CallSummary) => {
    if (!window.confirm(bi(lang, `Delete ${row.filename}? This cannot be undone.`, `حذف ${row.filename}؟ لا يمكن التراجع.`))) return;
    try { await api(`/calls/${row.id}`, 'DELETE'); } catch (e) { fail(e); }
    reload();
  };
  const onDrop = (e: DragEvent<HTMLDivElement>) => { e.preventDefault(); setDragging(false); void upload(e.dataTransfer.files); };

  return <>
    <PageHead title={t('audioUpload', lang)} subtitle={t('manageAudio', lang)}>
      {supervisor && <select className="select" value={owner} onChange={(e) => setOwner(e.target.value)} aria-label={t('assignTo', lang)} data-testid="select-owner"><option value="">{t('assignTo', lang)}: {t('myself', lang)}</option>{users.data?.filter((u) => u.role === 'employee' && u.active).map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</select>}
    </PageHead>
    <div className={`upload-zone ${dragging ? 'dragging' : ''}`} role="button" tabIndex={0} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') ref.current?.click(); }} onClick={() => ref.current?.click()} onDragOver={(e) => { e.preventDefault(); setDragging(true); }} onDragLeave={() => setDragging(false)} onDrop={onDrop} data-testid="dropzone-audio">
      <input ref={ref} type="file" accept=".wav,.mp3,.m4a,audio/wav,audio/mpeg,audio/mp4" multiple hidden onChange={(e) => void upload(e.target.files)} data-testid="input-audio-files" />
      <div className="upload-icon"><CloudUpload /></div><strong>{busy ? t('loading', lang) : t('dragDrop', lang)}</strong><p>{t('orBrowse', lang)}</p><small>{t('formats', lang)}</small>
    </div>
    {!data ? <Waiting lang={lang} error={error} /> : <Card title={t('uploadedFiles', lang)}><div className="table-wrap"><table className="data-table">
      <thead><tr>{['fileName', 'uploadDate', ...(supervisor ? ['agent'] : []), 'size', 'status', 'actions'].map((x) => <th key={x}>{t(x, lang)}</th>)}</tr></thead>
      <tbody>{data.map((r) => <tr key={r.id} data-testid={`row-recording-${r.id}`}>
        <td><span style={{ display: 'inline-flex', alignItems: 'center', gap: 7 }}><FileAudio size={13} color="#e34d59" />{r.filename}</span></td>
        <td>{when(r.createdAt, lang)}</td>{supervisor && <td>{r.agent}</td>}<td>{(r.size / 1048576).toFixed(1)} MB</td>
        <td><Badge value={r.status === 'processing' ? r.stage || 'processing' : r.status} lang={lang} />{r.status === 'failed' && <div className="row-error">{errorText(r.errorCode, lang)}</div>}</td>
        <td><div className="row-actions">
          {(r.status === 'uploaded' || r.status === 'failed') && <button className="btn btn-primary" onClick={() => void start(r.id)} data-testid={`button-analyze-${r.id}`}><Play />{t(r.status === 'failed' ? 'retry' : 'startAnalysis', lang)}</button>}
          {r.status === 'completed' && <Link className="btn" href={`/calls/${r.id}`} data-testid={`link-result-${r.id}`}>{t('open', lang)}</Link>}
          <a className="icon-btn" title={t('download', lang)} href={`/api/calls/${r.id}/audio?download=true`} data-testid={`button-download-${r.id}`}><Download size={13} /></a>
          {(supervisor || r.status === 'uploaded' || r.status === 'failed') && !pending(r.status) && <button className="icon-btn" title={t('remove', lang)} onClick={() => void remove(r)} data-testid={`button-remove-${r.id}`}><Trash2 size={13} /></button>}
        </div></td>
      </tr>)}
        {!data.length && <tr><td colSpan={6} className="empty-note">{t('noData', lang)}</td></tr>}
      </tbody></table></div></Card>}
  </>;
}

export function CallTable({ lang, rows, showAgent }: { lang: Lang; rows: CallSummary[]; showAgent: boolean }) {
  const keys = ['callId', 'dateTime', ...(showAgent ? ['agent'] : []), 'sentiment', 'emotion', 'score', 'outcome', 'actions'];
  return <div className="table-wrap"><table className="data-table"><thead><tr>{keys.map((k) => <th key={k}>{t(k, lang)}</th>)}</tr></thead><tbody>
    {rows.map((c) => <tr key={c.id} data-testid={`row-call-${c.id}`}>
      <td><Link className="id-link" href={`/calls/${c.id}`}>#{c.id}</Link></td><td>{when(c.createdAt, lang)}</td>{showAgent && <td>{c.agent}</td>}
      <td>{c.sentiment ? <Badge value={c.sentiment} lang={lang} /> : <Badge value={c.status} lang={lang} />}</td>
      <td>{c.emotions?.[0] ? `${t(c.emotions[0].label, lang)} ${c.emotions[0].intensity}` : '—'}</td>
      <td className="score" style={{ color: c.score == null ? '#8190a0' : c.score < 70 ? '#e34d59' : '#36b878' }}>{c.score == null ? '—' : `${c.score}%`}</td>
      <td>{c.outcome ? <Badge value={c.outcome} lang={lang} /> : '—'}</td>
      <td><Link className="icon-btn" href={`/calls/${c.id}`} aria-label={t('callDetails', lang)} data-testid={`link-call-${c.id}`}><MoreHorizontal size={15} /></Link></td>
    </tr>)}
    {!rows.length && <tr><td colSpan={keys.length} className="empty-note">{t('noResults', lang)}</td></tr>}
  </tbody></table></div>;
}

export function CallsPage({ lang, me }: Common) {
  const supervisor = me.role === 'supervisor';
  const [filters, setFilters] = useState<Filters>(noFilters);
  const [text, setText] = useState('');
  const [sentiment, setSentiment] = useState('');
  const [outcome, setOutcome] = useState('');
  const [minScore, setMinScore] = useState('');
  const [page, setPage] = useState(1);
  const users = useApi<User[]>(supervisor ? '/users' : null);
  const { data, error } = useApi<CallSummary[]>(`/calls${query(filters)}`, pollCalls);
  const needle = text.toLowerCase();
  const filtered = (data ?? []).filter((c) =>
    `${c.id} ${c.agent} ${c.filename} ${c.intent?.en ?? ''} ${c.intent?.ar ?? ''} ${c.keywords?.map((k) => `${k.en} ${k.ar}`).join(' ') ?? ''}`.toLowerCase().includes(needle)
    && (!sentiment || c.sentiment === sentiment) && (!outcome || c.outcome === outcome)
    && (!minScore || (c.score != null && (minScore === 'below' ? c.score < 70 : c.score >= 70))));
  const size = 8;
  const pages = Math.max(1, Math.ceil(filtered.length / size));
  const current = Math.min(page, pages);
  const clear = () => { setFilters(noFilters); setText(''); setSentiment(''); setOutcome(''); setMinScore(''); setPage(1); };
  return <>
    <PageHead title={supervisor ? t('callLogs', lang) : t('myCalls', lang)} subtitle={t('searchFilter', lang)}><button className="btn" onClick={clear} data-testid="button-clear-filters"><Filter />{bi(lang, 'Clear filters', 'مسح التصفية')}</button></PageHead>
    <div className="toolbar">
      <label className="searchbox"><Search /><input placeholder={t('searchCalls', lang)} value={text} onChange={(e) => { setText(e.target.value); setPage(1); }} data-testid="input-call-search" /></label>
      <FilterControls lang={lang} value={filters} onChange={(f) => { setFilters(f); setPage(1); }} employees={supervisor ? users.data : undefined} />
      <select className="select" value={sentiment} onChange={(e) => setSentiment(e.target.value)} aria-label={t('sentiment', lang)} data-testid="select-sentiment"><option value="">{bi(lang, 'All sentiments', 'كل التصنيفات')}</option>{['positive', 'neutral', 'negative'].map((v) => <option key={v} value={v}>{t(v, lang)}</option>)}</select>
      <select className="select" value={minScore} onChange={(e) => setMinScore(e.target.value)} aria-label={t('score', lang)} data-testid="select-score"><option value="">{t('score', lang)} · {t('all', lang)}</option><option value="below">{t('scoreLow', lang)}</option><option value="above">{t('scoreHigh', lang)}</option></select>
      <select className="select" value={outcome} onChange={(e) => setOutcome(e.target.value)} aria-label={t('outcome', lang)} data-testid="select-outcome"><option value="">{t('outcome', lang)} · {t('all', lang)}</option>{['resolved', 'unresolved', 'escalated'].map((v) => <option key={v} value={v}>{t(v, lang)}</option>)}</select>
    </div>
    {!data ? <Waiting lang={lang} error={error} /> : <Card>
      <CallTable lang={lang} rows={filtered.slice((current - 1) * size, current * size)} showAgent={supervisor} />
      <div className="table-foot"><span>{t('showing', lang)} {filtered.length ? (current - 1) * size + 1 : 0}–{Math.min(current * size, filtered.length)} {t('of', lang)} {filtered.length}</span>
        <div className="pagination"><button className="page-btn" onClick={() => setPage(Math.max(1, current - 1))} data-testid="button-page-prev"><ChevronLeft size={12} /></button><span className="page-btn active" style={{ display: 'grid', placeItems: 'center', padding: '0 6px' }}>{current} / {pages}</span><button className="page-btn" onClick={() => setPage(Math.min(pages, current + 1))} data-testid="button-page-next"><ChevronRight size={12} /></button></div></div>
    </Card>}
  </>;
}

