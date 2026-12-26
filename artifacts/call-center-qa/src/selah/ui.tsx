import type { ReactNode } from 'react';
import { bi, dict, errorText, t, type Lang } from './i18n';

const colors: Record<string, string> = {
  positive: 'green', neutral: 'blue', negative: 'red', resolved: 'green', unresolved: 'red', escalated: 'orange',
  completed: 'green', processing: 'blue', queued: 'blue', uploaded: 'gray', failed: 'red', active: 'green', disabled: 'gray',
  partial: 'orange', incomplete: 'red',
};

export function Badge({ value, lang }: { value: string; lang: Lang }) {
  const key = value.toLowerCase();
  return <span className={`badge ${colors[key] || 'gray'}`} data-testid={`status-${key}`}>{dict[key] ? t(key, lang) : value}</span>;
}

export function PageHead({ title, subtitle, children }: { title: string; subtitle?: string; children?: ReactNode }) {
  return <div className="page-head"><div><h1 className="page-title">{title}</h1>{subtitle && <p className="page-subtitle">{subtitle}</p>}</div><div style={{ display: 'flex', gap: 7, flexWrap: 'wrap' }}>{children}</div></div>;
}

export function Card({ title, children, className = '', action }: { title?: ReactNode; children: ReactNode; className?: string; action?: ReactNode }) {
  return <section className={`card ${className}`}>{title && <div className="card-head"><h2 className="card-title">{title}</h2>{action}</div>}{children}</section>;
}

export function Meta({ label, value }: { label: string; value: ReactNode }) {
  return <div className="meta-item"><small>{label}</small><strong>{value}</strong></div>;
}

export const Empty = ({ lang, text }: { lang: Lang; text?: string }) => <div className="empty-note">{text ?? t('noData', lang)}</div>;

/** Loading and error placeholder for a page whose data has not arrived. */
export const Waiting = ({ lang, error }: { lang: Lang; error?: string }) =>
  <Card><div className="empty-note" role="status">{error === 'not_found' ? bi(lang, 'Not found, or you do not have access.', 'غير موجود أو لا تملك صلاحية الوصول.') : error ? errorText(error, lang) : t('loading', lang)}</div></Card>;

export const initials = (name: string) => name.split(/\s+/).map((part) => part[0]).join('').slice(0, 2).toUpperCase();
