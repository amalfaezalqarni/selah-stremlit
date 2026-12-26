import { useCallback, useEffect, useRef, useState } from 'react';
import type { Lang } from './i18n';

export type Bi = { en: string; ar: string };
export type Role = 'supervisor' | 'employee';
export type User = { id: number; username: string; name: string; role: Role; active: boolean };
export type Me = User & { setup: { missing: string[] }; timezone: string };
export type CallStatus = 'uploaded' | 'queued' | 'processing' | 'completed' | 'failed';
export type EmotionScore = { label: string; intensity: number; confidence?: number | null };
export type Complaint = { category: string; text: Bi; sentence_ids: number[] };
export type CallSummary = {
  id: number; filename: string; size: number; duration: number | null; status: CallStatus; stage: string | null;
  errorCode: string | null; errorDetail: string | null; createdAt: string; ownerId: number; agent: string; coachingFlag: boolean;
  sentiment?: 'positive' | 'neutral' | 'negative'; outcome?: 'resolved' | 'unresolved' | 'escalated'; intent?: Bi;
  score?: number | null; satisfaction?: number | null; emotions?: EmotionScore[]; complaints?: Complaint[]; keywords?: Bi[]; alerts?: string[];
};
export type Segment = {
  id: number; speaker: string; role: 'agent' | 'customer' | 'unknown'; start: number; end: number; text: string;
  text_emotion: null | { primary: string; intensity: number; emotions: EmotionScore[]; cues: { text: string; emotion: string }[] };
  audio: { flags: string[]; events: string[]; ser: null | { label: string; score: number } };
};
export type Report = {
  summary: Bi; main_issue: Bi; intent: Bi; emotional_changes: Bi; text_findings: Bi; audio_findings: Bi; conclusions: Bi;
  complaints: Complaint[]; requests: { text: Bi }[]; customer_emotions: EmotionScore[]; recommendations: Bi[]; keywords: Bi[];
  satisfaction: number | null; active_listening: number | null; checklist: Record<string, { status: string }>;
};
export type Result = {
  asr: { model: string }; llm: { model: string };
  audio: { duration: number; layout: string; peaks: number[] };
  speakers: { method: string; agent: string | null };
  segments: Segment[];
  audio_analysis: { status: string; model: string | null; error: string | null };
  report: Report;
  metrics: { qa_score: number | null; dead_air_s: number; overtalk_s: number | null };
  timings: Record<string, number>;
};
export type CallDetail = CallSummary & {
  result: Result | null;
  partialTranscript: { id: number; speaker: string; start: number; text: string }[] | null;
  annotations: { id: number; time: number | null; text: string; author: string }[];
};
export type Stats = {
  totalUploaded: number; totalAnalyzed: number; satisfaction: number | null; avgQa: number | null; alertCount: number;
  sentiment: { positive: number; neutral: number; negative: number };
  trend: { date: string; satisfaction: number | null; qa: number | null; calls: number; negative: number }[];
  emotions: { label: string; calls: number; avgIntensity: number }[];
  complaints: { category: string; count: number; example: Bi & { callId: number } }[];
  topics: Bi[];
  agents: { id: number; name: string; calls: number; avgQa: number | null; satisfaction: number | null; negative: number; alerts: number }[];
  alerts: { callId: number; agent: string; createdAt: string; kinds: string[] }[];
};

export class ApiError extends Error {
  constructor(public status: number, public code: string) { super(code); }
}

export async function api<T = unknown>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (method !== 'GET') headers['X-SELAH-Request'] = '1';
  const isForm = body instanceof FormData;
  if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json';
  const response = await fetch(`/api${path}`, {
    method, headers, credentials: 'same-origin',
    body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
  });
  if (!response.ok) {
    let code = `http_${response.status}`;
    try { const data = await response.json(); if (typeof data.detail === 'string') code = data.detail; } catch { /* not JSON */ }
    if (response.status === 413) code = 'file_too_large';
    if (response.status === 401 && path !== '/auth/login') window.dispatchEvent(new Event('selah-signed-out'));
    throw new ApiError(response.status, code);
  }
  return response.json() as Promise<T>;
}

/** Load a resource; `poll` returns a delay in ms while the data is still changing. */
export function useApi<T>(path: string | null, poll?: (data: T) => number | false) {
  const [state, setState] = useState<{ path: string | null; data?: T; error?: string }>({ path });
  const [tick, setTick] = useState(0);
  const pollRef = useRef(poll);
  pollRef.current = poll;
  useEffect(() => {
    if (!path) return;
    let cancelled = false;
    let timer: number | undefined;
    const load = async () => {
      try {
        const data = await api<T>(path);
        if (cancelled) return;
        setState({ path, data });
        const delay = pollRef.current?.(data);
        if (delay) timer = window.setTimeout(load, delay);
      } catch (error) {
        if (!cancelled) setState((old) => ({ path, data: old.path === path ? old.data : undefined, error: (error as ApiError).code }));
      }
    };
    void load();
    return () => { cancelled = true; window.clearTimeout(timer); };
  }, [path, tick]);
  const reload = useCallback(() => setTick((value) => value + 1), []);
  const current = state.path === path ? state : { data: undefined, error: undefined };
  return { data: current.data, error: current.error, reload };
}

export const pending = (status: CallStatus) => status === 'queued' || status === 'processing';

export const clock = (seconds: number | null | undefined) =>
  seconds == null || !Number.isFinite(seconds) ? '—'
    : `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;

export function storedTimezone(fallback = 'Asia/Riyadh'): string {
  try { return localStorage.getItem('selah-timezone') || fallback; } catch { return fallback; }
}

export const when = (iso: string, lang: Lang) =>
  new Intl.DateTimeFormat(lang === 'ar' ? 'ar-SA-u-ca-gregory-nu-latn' : 'en-US',
    { dateStyle: 'medium', timeStyle: 'short', timeZone: storedTimezone() }).format(new Date(iso));
