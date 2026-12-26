import { useRef, useState, type CSSProperties } from 'react';
import { useParams } from 'wouter';
import { Check, ChevronDown, Download, Pause, Play, Plus, Search, SkipBack, SkipForward, Volume2, X } from 'lucide-react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, ApiError, clock, pending, useApi, when, type CallDetail, type Me, type Result, type Segment } from './api';
import { bi, errorText, t, type Lang } from './i18n';
import { Badge, Card, Empty, Meta, PageHead, Waiting } from './ui';

export const CHECKS = ['greeting', 'idCheck', 'serviceExplanation', 'disclaimers', 'resolutionSteps', 'closing'];
const NEGATIVE = ['anger', 'frustration', 'annoyance', 'sadness', 'disappointment', 'anxiety', 'fear', 'confusion', 'dissatisfaction'];
const percent = (value: number | null | undefined) => (value == null ? '—' : `${value}%`);
const roleName = (role: string, lang: Lang) => t(role === 'agent' ? 'agentSpeaker' : role === 'customer' ? 'customer' : 'unknownSpeaker', lang);

export function VoiceTags({ segment, lang }: { segment: Segment; lang: Lang }) {
  const { ser, flags, events } = segment.audio;
  if (!ser && !flags.length && !events.length) return null;
  return <div className="tag-line"><span className="tag-kind">{t('voiceSignal', lang)}</span>
    {ser && <span className="tag voice">{t(ser.label, lang)} · {t('modelScore', lang)} {Math.round(ser.score * 100)}%</span>}
    {flags.map((f) => <span className="tag" key={f}>{t(f, lang)}</span>)}
    {events.map((e, i) => <span className="tag" key={i}>{e}</span>)}
  </div>;
}

export function TextTags({ segment, lang }: { segment: Segment; lang: Lang }) {
  const emotion = segment.text_emotion;
  if (!emotion) return <div className="tag-line"><span className="tag-kind">{t('textSignal', lang)}</span><span className="tag">{t('notAnalysed', lang)}</span></div>;
  return <div className="tag-line"><span className="tag-kind">{t('textSignal', lang)}</span>
    {emotion.emotions.map((e) => <span key={e.label} className={`tag ${NEGATIVE.includes(e.label) ? 'bad' : 'good'}`} title={e.confidence == null ? undefined : `${t('confidence', lang)} ${Math.round(e.confidence * 100)}%`}>{t(e.label, lang)} {e.intensity}/100</span>)}
    {emotion.cues.map((c, i) => <span className="tag cue" key={i} dir="rtl" title={t(c.emotion, lang)}>«{c.text}»</span>)}
  </div>;
}

export function EmotionBars({ lang, result }: { lang: Lang; result: Result }) {
  const emotions = result.report.customer_emotions;
  if (!emotions.length) return <Empty lang={lang} text={t('none', lang)} />;
  return <div className="sentiment-bars">{emotions.map((e) => <div className="sentiment-bar-row wide" key={e.label}>
    <span>{t(e.label, lang)}</span><div className="sentiment-track"><div className="sentiment-fill" style={{ width: `${e.intensity}%`, background: NEGATIVE.includes(e.label) ? '#e34d59' : e.label === 'neutrality' ? '#1672e8' : '#36b878' }} /></div><b>{e.intensity}</b>
  </div>)}</div>;
}

function Timeline({ lang, result }: { lang: Lang; result: Result }) {
  const points = result.segments.filter((s) => s.role === 'customer' && s.text_emotion).map((s) => {
    const all = s.text_emotion!.emotions;
    return { at: clock(s.start), negative: Math.max(0, ...all.filter((e) => NEGATIVE.includes(e.label)).map((e) => e.intensity)), positive: Math.max(0, ...all.filter((e) => !NEGATIVE.includes(e.label) && e.label !== 'neutrality').map((e) => e.intensity)) };
  });
  if (points.length < 2) return null;
  return <><h3 className="card-title">{t('intensityTimeline', lang)}</h3><div style={{ height: 140, direction: 'ltr' }}><ResponsiveContainer><LineChart data={points} margin={{ top: 8, right: 7, left: -28, bottom: 0 }}><CartesianGrid stroke="#edf1f5" vertical={false} /><XAxis dataKey="at" tick={{ fontSize: 8, fill: '#8793a1' }} /><YAxis domain={[0, 100]} tick={{ fontSize: 8, fill: '#8793a1' }} /><Tooltip contentStyle={{ fontSize: 10 }} /><Line dataKey="negative" name={t('negative', lang)} stroke="#e34d59" dot={{ r: 2 }} /><Line dataKey="positive" name={t('positive', lang)} stroke="#36b878" dot={{ r: 2 }} /></LineChart></ResponsiveContainer></div></>;
}

export function Checklist({ lang, result }: { lang: Lang; result: Result }) {
  return <div className="qa-checks">{CHECKS.map((key) => {
    const status = result.report.checklist[key]?.status ?? 'not_applicable';
    const tone = status === 'completed' ? '' : status === 'partial' ? 'warn' : status === 'incomplete' ? 'fail' : 'na';
    return <div className="qa-check" key={key}><span className={`check-icon ${tone}`}>{status === 'incomplete' ? <X /> : <Check />}</span><span>{t(key, lang)}</span><span style={{ marginInlineStart: 'auto' }}>{t(status, lang)}</span></div>;
  })}</div>;
}

export function VoiceNotice({ lang, result }: { lang: Lang; result: Result }) {
  const { status, error } = result.audio_analysis;
  if (status === 'ok') return <p className="fine-print">{t('voiceNote', lang)}</p>;
  return <p className="fine-print warn">{t(status === 'partial' ? 'voicePartial' : 'voiceUnavailable', lang)}{error ? ` — ${error}` : ''}</p>;
}

function Player({ call, lang, audioRef, onTime }: { call: CallDetail; lang: Lang; audioRef: React.RefObject<HTMLAudioElement | null>; onTime: (s: number) => void }) {
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [mediaDuration, setMediaDuration] = useState(0);
  const [speed, setSpeed] = useState(1);
  const duration = call.duration ?? mediaDuration;
  const progress = duration ? Math.min(100, (time / duration) * 100) : 0;
  const peaks = call.result?.audio.peaks ?? Array.from({ length: 82 }, () => 0.15);
  const seek = (value: number) => { const media = audioRef.current; if (media && duration) media.currentTime = Math.max(0, Math.min(duration, (value / 100) * duration)); };
  const toggle = () => { const media = audioRef.current; if (!media) return; if (media.paused) void media.play().catch(() => setPlaying(false)); else media.pause(); };
  const changeSpeed = () => { const next = speed === 1 ? 1.5 : speed === 1.5 ? 2 : 1; setSpeed(next); if (audioRef.current) audioRef.current.playbackRate = next; };
  return <Card><div className="card-head"><h2 className="card-title">{t('callRecording', lang)}</h2><a className="icon-btn" href={`/api/calls/${call.id}/audio?download=true`} title={t('download', lang)}><Download size={13} /></a></div>
    <div className="player-card" dir="ltr">
      <div className="player-top">
        <button className="icon-btn" aria-label="Skip back" onClick={() => seek(progress - 5)}><SkipBack size={14} /></button>
        <button className="play-button" aria-label={t(playing ? 'pause' : 'play', lang)} onClick={toggle} data-testid="button-audio-play">{playing ? <Pause /> : <Play />}</button>
        <button className="icon-btn" aria-label="Skip forward" onClick={() => seek(progress + 5)}><SkipForward size={14} /></button>
        <span className="track-time">{clock(time)} / {clock(duration || null)}</span>
        <button className="speed" onClick={changeSpeed} data-testid="button-audio-speed">{speed}×</button>
        <Volume2 size={14} color="#738397" />
        <input aria-label={bi(lang, 'Volume', 'مستوى الصوت')} className="volume-range" type="range" min="0" max="1" step="0.05" defaultValue="1" onChange={(e) => { if (audioRef.current) audioRef.current.volume = Number(e.target.value); }} data-testid="input-audio-volume" />
      </div>
      <div className="waveform" onClick={(e) => { const box = e.currentTarget.getBoundingClientRect(); if (box.width) seek(((e.clientX - box.left) / box.width) * 100); }} data-testid="audio-waveform">
        {peaks.map((peak, i) => <i key={i} className={(i / peaks.length) * 100 < progress ? 'played' : ''} style={{ '--h': `${6 + Math.round(peak * 56)}px` } as CSSProperties} />)}
      </div>
      <input aria-label="Audio progress" className="range" type="range" min="0" max="100" step="0.1" value={progress} onChange={(e) => seek(Number(e.target.value))} data-testid="input-audio-progress" />
      <div className="timeline"><span>00:00</span><span>{clock(duration || null)}</span></div>
      <audio ref={audioRef} src={`/api/calls/${call.id}/audio`} preload="metadata" hidden
        onLoadedMetadata={(e) => { if (Number.isFinite(e.currentTarget.duration)) setMediaDuration(e.currentTarget.duration); }}
        onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onEnded={() => setPlaying(false)}
        onTimeUpdate={(e) => { setTime(e.currentTarget.currentTime); onTime(e.currentTarget.currentTime); }} />
    </div></Card>;
}

export function CallDetailPage({ lang, me, notify }: { lang: Lang; me: Me; notify: (m: string) => void }) {
  const { id } = useParams();
  const { data: call, error, reload } = useApi<CallDetail>(/^\d+$/.test(id ?? '') ? `/calls/${id}` : null, (c) => (pending(c.status) ? 2500 : false));
  if (!call) return <Waiting lang={lang} error={/^\d+$/.test(id ?? '') ? error : 'not_found'} />;
  return <Detail key={call.id} call={call} lang={lang} me={me} notify={notify} reload={reload} />;
}

function Detail({ call, lang, me, notify, reload }: { call: CallDetail; lang: Lang; me: Me; notify: (m: string) => void; reload: () => void }) {
  const [tab, setTab] = useState('transcript');
  const [search, setSearch] = useState('');
  const [menu, setMenu] = useState(false);
  const [note, setNote] = useState('');
  const audioRef = useRef<HTMLAudioElement>(null);
  const position = useRef(0);
  const result = call.result;
  const supervisor = me.role === 'supervisor';
  const tabs = ['transcript', 'emotionsTab', 'scorecard', 'summary', 'annotations', 'callInfo'];
  const act = async (request: Promise<unknown>) => { try { await request; } catch (e) { notify(errorText((e as ApiError).code, lang)); } setMenu(false); reload(); };
  const jump = (start: number) => { const media = audioRef.current; if (media) { media.currentTime = start; void media.play().catch(() => undefined); } };
  const otherSpeaker = result && result.speakers.method !== 'llm' ? result.segments.find((s) => s.speaker !== result.speakers.agent)?.speaker : undefined;
  const rows: (Segment | NonNullable<CallDetail['partialTranscript']>[number])[] = result?.segments ?? call.partialTranscript ?? [];
  const needle = search.toLowerCase();
  const share = (role: string) => {
    const own = result?.segments.filter((s) => s.role === role && s.text_emotion) ?? [];
    return own.length ? Math.round((100 * own.filter((s) => !NEGATIVE.includes(s.text_emotion!.primary)).length) / own.length) : null;
  };
  const addNote = async () => { if (!note.trim()) return; await act(api(`/calls/${call.id}/annotations`, 'POST', { text: note, time: position.current })); setNote(''); };

  return <>
    <div className="detail-head"><div><h1 className="page-title">{t('callWord', lang)} #{call.id}</h1><div className="detail-meta"><span>{when(call.createdAt, lang)}</span><span>• {clock(call.duration)}</span><span>• {call.agent}</span>{call.sentiment && <Badge value={call.sentiment} lang={lang} />}{call.coachingFlag && <Badge value={bi(lang, 'Coaching flagged', 'تمت الإشارة للتدريب')} lang={lang} />}</div></div>
      <div className="action-wrap"><button className="btn" onClick={() => setMenu(!menu)} data-testid="button-call-actions">{t('actions', lang)} <ChevronDown size={12} /></button>{menu && <div className="action-menu">
        <button onClick={() => { setTab('annotations'); setMenu(false); }} data-testid="action-annotate">{bi(lang, 'View annotations', 'عرض التعليقات')}</button>
        {supervisor && <button onClick={() => void act(api(`/calls/${call.id}`, 'PATCH', { coachingFlag: !call.coachingFlag }))} data-testid="action-coaching">{call.coachingFlag ? bi(lang, 'Remove coaching flag', 'إزالة علامة التدريب') : bi(lang, 'Mark for coaching', 'وضع علامة للتدريب')}</button>}
        {!pending(call.status) && <button onClick={() => void act(api(`/calls/${call.id}/analyze`, 'POST', {}))} data-testid="action-reanalyze">{t('reanalyze', lang)}</button>}
        {otherSpeaker && !pending(call.status) && <button onClick={() => void act(api(`/calls/${call.id}/analyze`, 'POST', { agentSpeaker: otherSpeaker }))} data-testid="action-swap">{t('swapSpeakers', lang)}</button>}
        {result && <a className="menu-link" href={`/api/calls/${call.id}/report.pdf?lang=${lang}`} data-testid="action-download-report"><Download size={12} />{t('exportPdf', lang)}</a>}
      </div>}</div></div>
    {call.status !== 'completed' && <div className={`notice ${call.status === 'failed' ? 'bad' : ''}`} role="status">
      {call.status === 'failed' ? <><span>{errorText(call.errorCode, lang)}{call.errorDetail && <small dir="ltr">{call.errorDetail}</small>}</span><button className="btn" onClick={() => void act(api(`/calls/${call.id}/analyze`, 'POST', {}))}>{t('retry', lang)}</button></>
        : call.status === 'uploaded' ? <><span>{t('uploaded', lang)}</span><button className="btn btn-primary" onClick={() => void act(api(`/calls/${call.id}/analyze`, 'POST', {}))}>{t('startAnalysis', lang)}</button></>
          : <span>{t(call.stage || 'queued', lang)}…</span>}
    </div>}
    <div className="detail-layout">
      <Card className="transcript-card"><div className="tabs">{tabs.map((key) => <button className={`tab ${tab === key ? 'active' : ''}`} onClick={() => setTab(key)} key={key} data-testid={`tab-${key}`}>{t(key, lang)}</button>)}</div>
        {tab === 'transcript' ? <>
          <label className="transcript-search"><Search size={13} /><input placeholder={t('searchTranscript', lang)} value={search} onChange={(e) => setSearch(e.target.value)} data-testid="input-transcript-search" /></label>
          <div className="transcript-body" data-testid="list-transcript">{rows.filter((m) => m.text.toLowerCase().includes(needle)).map((m) => {
            const role = 'role' in m ? m.role : 'unknown';
            return <div className={`msg ${role === 'agent' ? 'agent' : ''}`} key={m.id}><div className="msg-avatar">{role === 'agent' ? 'A' : role === 'customer' ? 'C' : '?'}</div><div><div className="msg-top"><strong>{roleName(role, lang)}</strong><button className="time-link" onClick={() => jump(m.start)}>{clock(m.start)}</button></div><div className="bubble">{m.text}</div></div></div>;
          })}{!rows.length && <Empty lang={lang} />}</div>
        </> : <div className="card-body tab-body">
          {tab === 'emotionsTab' ? (result ? <>
            <h3 className="card-title">{t('emotionIntensity', lang)}</h3><EmotionBars lang={lang} result={result} />
            <Timeline lang={lang} result={result} />
            <h3 className="card-title">{t('sentences', lang)}</h3><VoiceNotice lang={lang} result={result} />
            {result.segments.map((s) => <div className="sentence" key={s.id}><div className="msg-top"><strong>{roleName(s.role, lang)}</strong><button className="time-link" onClick={() => jump(s.start)}>{clock(s.start)}</button></div><p dir="rtl">{s.text}</p><TextTags segment={s} lang={lang} /><VoiceTags segment={s} lang={lang} /></div>)}
          </> : <Empty lang={lang} />)
            : tab === 'scorecard' ? (result ? <><h3 className="card-title">{t('scorecard', lang)}</h3><Checklist lang={lang} result={result} /></> : <Empty lang={lang} />)
              : tab === 'summary' ? (result ? <><h3 className="card-title">{t('summary', lang)}</h3><p className="prose-note">{result.report.summary[lang]}</p><h3 className="card-title">{t('conclusions', lang)}</h3><p className="prose-note">{result.report.conclusions[lang]}</p></> : <Empty lang={lang} />)
                : tab === 'annotations' ? <><h3 className="card-title">{t('annotations', lang)}</h3>
                  {call.annotations.map((a) => <div className="feedback" key={a.id}><p><strong>{a.author}</strong> · {clock(a.time)}</p><p>{a.text}</p></div>)}
                  <textarea className="note-input" value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} placeholder={t('notePlaceholder', lang)} />
                  <button className="btn" onClick={() => void addNote()} data-testid="button-add-annotation"><Plus />{bi(lang, 'Add annotation', 'إضافة تعليق')}</button></>
                  : <><h3 className="card-title">{t('callInfo', lang)}</h3><div className="report-meta">
                    <Meta label={t('callId', lang)} value={`#${call.id}`} /><Meta label={t('dateTime', lang)} value={when(call.createdAt, lang)} />
                    <Meta label={t('agent', lang)} value={call.agent} /><Meta label={t('duration', lang)} value={clock(call.duration)} />
                    <Meta label={t('intent', lang)} value={call.intent?.[lang] ?? '—'} /><Meta label={t('outcome', lang)} value={call.outcome ? t(call.outcome, lang) : '—'} />
                    <Meta label={t('fileName', lang)} value={call.filename} />
                    {result && <><Meta label="Speech-to-text" value={result.asr.model} /><Meta label="Qwen3" value={result.llm.model} /><Meta label={t('voiceSignal', lang)} value={result.audio_analysis.model ?? '—'} /><Meta label={bi(lang, 'Processing time', 'زمن المعالجة')} value={`${result.timings.total}s`} /></>}
                  </div></>}
        </div>}
      </Card>
      <div>
        <Player call={call} lang={lang} audioRef={audioRef} onTime={(s) => { position.current = s; }} />
        {result && <><Card title={t('sentiment', lang)} className="analysis-card"><div className="card-body sentiment-bars">
          {(['customer', 'agent'] as const).map((role) => <div className="sentiment-bar-row" key={role}><span>{roleName(role, lang)}</span><div className="sentiment-track"><div className="sentiment-fill" style={{ width: `${share(role) ?? 0}%`, background: role === 'customer' ? '#e34d59' : '#36b878' }} /></div><b>{percent(share(role))}</b></div>)}
          <p className="fine-print">{t('nonNegative', lang)}</p></div></Card>
          <Card title={t('keywords', lang)} className="analysis-card"><div className="card-body keyword-list">{result.report.keywords.map((k, i) => <span className="keyword" key={i}>{k[lang]}</span>)}</div></Card></>}
      </div>
      <div className="qa-column"><Card title={t('aiAnalysis', lang)}>{result ? <div className="qa-card">
        <div className="qa-score-wrap"><div className="score-ring"><strong>{percent(result.metrics.qa_score)}</strong></div><small>{t('score', lang)} · {t('aiEstimate', lang)}</small>{result.metrics.qa_score != null && result.metrics.qa_score < 70 && <span className="badge red qa-status">{t('improvement', lang)}</span>}</div>
        <Checklist lang={lang} result={result} />
        <div className="feedback"><h4>{t('feedback', lang)}</h4>{result.report.recommendations.map((r, i) => <p key={i}>• {r[lang]}</p>)}{!result.report.recommendations.length && <p>{t('none', lang)}</p>}</div>
      </div> : <Empty lang={lang} />}</Card></div>
    </div>
  </>;
}

export function ReportBody({ lang, result }: { lang: Lang; result: Result }) {
  const report = result.report;
  const section = (key: string, children: React.ReactNode, className = '') => <div className={`report-section ${className}`}><h3>{t(key, lang)}</h3>{children}</div>;
  const items = (list: { text: { en: string; ar: string } }[]) => list.length ? list.map((c, i) => <p key={i}>• {c.text[lang]}</p>) : <p>{t('none', lang)}</p>;
  return <>
    {section('callSummary', <p>{report.summary[lang]}</p>)}
    {section('mainIssue', <p>{report.main_issue[lang]}</p>)}
    {section('complaints', items(report.complaints))}
    {section('requests', items(report.requests))}
    {section('emotionIntensity', <EmotionBars lang={lang} result={result} />)}
    {section('emotionChanges', <p>{report.emotional_changes[lang]}</p>)}
    {section('textFindings', <p>{report.text_findings[lang]}</p>, 'finding-text')}
    {section('audioFindings', <><p>{report.audio_findings[lang]}</p><VoiceNotice lang={lang} result={result} /></>, 'finding-audio')}
    {section('conclusions', <p>{report.conclusions[lang]}</p>)}
    {section('keyMetrics', <div className="metrics">
      <div className="metric-box"><small>{t('deadAir', lang)}</small><strong>{clock(result.metrics.dead_air_s)}</strong></div>
      <div className="metric-box"><small>{t('overtalk', lang)}</small><strong>{clock(result.metrics.overtalk_s)}</strong></div>
      <div className="metric-box"><small>{t('activeListening', lang)}</small><strong>{percent(report.active_listening)}</strong></div>
    </div>)}
  </>;
}

