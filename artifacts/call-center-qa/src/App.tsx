import { useEffect, useState, type FormEvent } from 'react';
import { Link, Redirect, Route, Switch, useLocation } from 'wouter';
import { BarChart3, Bell, BookOpen, Check, ChevronRight, CloudUpload, Headphones, LayoutDashboard, ListChecks, LogOut, Menu, Settings, Users, X } from 'lucide-react';
import { api, ApiError, useApi, type Me, type Stats } from './selah/api';
import { AudioUpload, CallsPage } from './selah/calls';
import { CallDetailPage } from './selah/detail';
import { bi, errorText, t, type Lang } from './selah/i18n';
import { AddDocumentModal, initialDocs, KnowledgeBase } from './selah/knowledge';
import { Agents, Coaching, Dashboard, Reports, SettingsPage } from './selah/pages';
import { initials } from './selah/ui';

const storedLang = (): Lang => { try { return localStorage.getItem('selah-lang') === 'ar' ? 'ar' : 'en'; } catch { return 'en'; } };

function Brand() {
  return <div className="brand"><div className="brand-mark"><Headphones size={14} /></div><div className="brand-name">SELAH<small>INTELLIGENCE PLATFORM</small></div></div>;
}

function Login({ lang, setLang, done }: { lang: Lang; setLang: (l: Lang) => void; done: () => void }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try { await api('/auth/login', 'POST', { username, password }); done(); } catch (err) { setError((err as ApiError).code); }
  };
  return <div className={`login-page ${lang === 'ar' ? 'rtl' : ''}`}><form className="card login-card" onSubmit={submit}>
    <div className="login-brand"><Brand /></div>
    <div className="card-body">
      <div className="form-field"><label htmlFor="username">{t('username', lang)}</label><input id="username" autoComplete="username" required autoFocus value={username} onChange={(e) => setUsername(e.target.value)} data-testid="input-username" /></div>
      <div className="form-field"><label htmlFor="password">{t('password', lang)}</label><input id="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} data-testid="input-password" /></div>
      {error && <p className="row-error" role="alert">{errorText(error, lang)}</p>}
      <div className="modal-actions" style={{ justifyContent: 'space-between' }}><button type="button" className="lang-btn" onClick={() => setLang(lang === 'en' ? 'ar' : 'en')}>{lang === 'en' ? 'العربية' : 'English'}</button><button className="btn btn-primary" data-testid="button-sign-in">{t('signIn', lang)}</button></div>
    </div>
  </form></div>;
}

function App() {
  const [lang, setLang] = useState<Lang>(storedLang);
  const [session, setSession] = useState<{ me: Me | null; loading: boolean }>({ me: null, loading: true });
  const refresh = () => api<Me>('/auth/me').then((me) => setSession({ me, loading: false }), () => setSession({ me: null, loading: false }));
  useEffect(() => { document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr'; document.documentElement.lang = lang; try { localStorage.setItem('selah-lang', lang); } catch { /* preference only */ } }, [lang]);
  useEffect(() => {
    void refresh();
    const signedOut = () => setSession({ me: null, loading: false });
    window.addEventListener('selah-signed-out', signedOut);
    return () => window.removeEventListener('selah-signed-out', signedOut);
  }, []);
  if (session.loading) return <div className="login-page">{t('loading', lang)}</div>;
  if (!session.me) return <Login lang={lang} setLang={setLang} done={() => void refresh()} />;
  return <Workspace key={session.me.id} me={session.me} lang={lang} setLang={setLang} />;
}

function Workspace({ me, lang, setLang }: { me: Me; lang: Lang; setLang: (l: Lang) => void }) {
  const [location, setLocation] = useLocation();
  const [docs, setDocs] = useState(initialDocs);
  const [modal, setModal] = useState(false);
  const [toast, setToast] = useState('');
  const [mobileNav, setMobileNav] = useState(false);
  const supervisor = me.role === 'supervisor';
  const stats = useApi<Stats>(supervisor ? '/stats' : null, () => 30000);
  useEffect(() => { if (!toast) return; const timer = setTimeout(() => setToast(''), 3500); return () => clearTimeout(timer); }, [toast]);
  const signOut = async () => { try { await api('/auth/logout', 'POST'); } finally { setLocation('/'); window.dispatchEvent(new Event('selah-signed-out')); } };

  const home = supervisor ? '/dashboard' : '/audio-upload';
  const nav = supervisor
    ? [{ href: '/dashboard', key: 'dashboard', Icon: LayoutDashboard }, { href: '/calls', key: 'calls', Icon: Headphones }, { href: '/audio-upload', key: 'audioUpload', Icon: CloudUpload }, { href: '/coaching', key: 'coaching', Icon: ListChecks }, { href: '/knowledge-base', key: 'knowledge', Icon: BookOpen }, { href: '/reports', key: 'reports', Icon: BarChart3 }, { href: '/agents', key: 'agents', Icon: Users }, { href: '/settings', key: 'settings', Icon: Settings }]
    : [{ href: '/audio-upload', key: 'audioUpload', Icon: CloudUpload }, { href: '/calls', key: 'myCalls', Icon: Headphones }, { href: '/reports', key: 'reports', Icon: BarChart3 }, { href: '/settings', key: 'settings', Icon: Settings }];
  const active = location.startsWith('/calls/') ? '/calls' : location === '/' ? home : location;
  const alerts = stats.data?.alertCount ?? 0;
  const missing = me.setup.missing;

  return <div className={`app-shell ${lang === 'ar' ? 'rtl' : ''}`}>
    <aside className="sidebar">
      <Brand />
      <div className="nav-group"><div className="nav-label">{t('workspace', lang)}</div>{nav.map(({ href, key, Icon }) => <Link key={key} href={href} className={`nav-link ${active === href ? 'active' : ''}`} data-testid={`link-${key}`}><Icon /><span>{t(key, lang)}</span></Link>)}</div>
      <div className="sidebar-foot"><div className="avatar">{initials(me.name)}</div><span>{t(me.role, lang)}<br /><small style={{ color: '#8194a8' }}>{me.username}</small></span><button className="icon-btn" style={{ marginInlineStart: 'auto' }} onClick={() => void signOut()} title={t('signOut', lang)} data-testid="button-sign-out"><LogOut size={15} /></button></div>
    </aside>
    <main className="main">
      <header className="topbar">
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}><button className="icon-btn mobile-menu" aria-label="Menu" onClick={() => setMobileNav(!mobileNav)} data-testid="button-mobile-menu"><Menu size={16} /></button><span className="crumb">SELAH <ChevronRight size={12} style={{ verticalAlign: 'middle' }} /> {t(nav.find((n) => n.href === active)?.key || 'dashboard', lang)}</span></div>
        <div className="top-actions"><button className="lang-btn" onClick={() => setLang(lang === 'en' ? 'ar' : 'en')} data-testid="button-language">{lang === 'en' ? 'العربية' : 'English'}</button>
          {supervisor && <button className="icon-btn bell" aria-label={t('criticalAlerts', lang)} data-testid="button-notifications" onClick={() => { if (alerts) setLocation('/dashboard'); setToast(alerts ? `${t('criticalAlerts', lang)}: ${alerts}` : t('noNewNotifications', lang)); }}><Bell size={15} />{alerts > 0 && <i>{alerts}</i>}</button>}
          <div className="profile-mini"><div className="avatar">{initials(me.name)}</div><span>{t(me.role, lang)}<br /><small style={{ color: '#99a4b0' }}>{me.name}</small></span></div></div>
      </header>
      {mobileNav && <div className="mobile-nav-pop">{nav.map(({ href, key }) => <Link key={key} href={href} onClick={() => setMobileNav(false)}>{t(key, lang)}</Link>)}</div>}
      <div className="content">
        {missing.length > 0 && <div className="notice bad"><span>{supervisor ? `${t('err_not_configured', lang)} ${missing.join(', ')}` : bi(lang, 'Analysis is not set up yet. Please tell your supervisor.', 'التحليل غير مهيأ بعد. يرجى إبلاغ المشرف.')}</span></div>}
        <Switch>
          <Route path="/audio-upload"><AudioUpload lang={lang} me={me} notify={setToast} /></Route>
          <Route path="/calls"><CallsPage lang={lang} me={me} notify={setToast} /></Route>
          <Route path="/calls/:id"><CallDetailPage lang={lang} me={me} notify={setToast} /></Route>
          <Route path="/reports"><Reports lang={lang} me={me} /></Route>
          <Route path="/settings"><SettingsPage lang={lang} setLang={setLang} me={me} signOut={() => void signOut()} notify={setToast} /></Route>
          {supervisor && <Route path="/dashboard"><Dashboard lang={lang} /></Route>}
          {supervisor && <Route path="/coaching"><Coaching lang={lang} me={me} /></Route>}
          {supervisor && <Route path="/knowledge-base"><KnowledgeBase lang={lang} docs={docs} setDocs={setDocs} open={() => setModal(true)} notify={setToast} /></Route>}
          {supervisor && <Route path="/agents"><Agents lang={lang} me={me} notify={setToast} /></Route>}
          <Route><Redirect to={home} /></Route>
        </Switch>
      </div>
    </main>
    {modal && <AddDocumentModal lang={lang} close={() => setModal(false)} add={(doc) => { setDocs((cur) => [doc, ...cur]); setModal(false); setToast(t('documentAdded', lang)); }} />}
    {toast && <div className="toast" role="status" data-testid="status-toast"><Check size={14} />{toast}<button onClick={() => setToast('')} aria-label="Dismiss"><X size={13} /></button></div>}
  </div>;
}

export default App;
