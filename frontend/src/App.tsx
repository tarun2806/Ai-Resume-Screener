import { useCallback, useEffect, useState } from 'react';
import { Github, LogOut, Loader2 } from 'lucide-react';
import LandingPage from './components/LandingPage';
import AuthPage from './pages/AuthPage';
import Dashboard from './pages/Dashboard';
import Analysis, { type ImproveContext } from './pages/Analysis';
import Editor from './pages/Editor';
import Resumes from './pages/Resumes';
import Documents from './pages/Documents';
import Profile from './pages/Profile';
import Settings from './pages/Settings';
import type { BuilderSeed } from './components/ResumeBuilder';
import type { ApplicantResumeDocumentMeta, LibraryResume } from './lib/api';
import { authApi, tokenStore, libraryApi, applicantResumeApi } from './lib/api';

const GITHUB_URL = 'https://github.com/tarun2806/Ai-Resume-Screener';

type Page = 'dashboard' | 'analysis' | 'builder' | 'resumes' | 'documents' | 'profile' | 'settings';

const WORKSPACE_NAV: { id: Page; label: string }[] = [
  { id: 'dashboard', label: 'Dashboard' },
  { id: 'analysis', label: 'Resume Analysis' },
  { id: 'builder', label: 'Resume Builder' },
  { id: 'resumes', label: 'My Resumes' },
  { id: 'documents', label: 'Versions' },
  { id: 'profile', label: 'Career Profile' },
  { id: 'settings', label: 'Settings' },
];

function WorkspaceNav({ page, onNavigate }: { page: Page; onNavigate: (p: Page) => void }) {
  return (
    <nav aria-label="Workspace" className="hidden lg:flex flex-col gap-1 w-52 shrink-0">
      {WORKSPACE_NAV.map((l) => (
        <button
          key={l.id}
          onClick={() => onNavigate(l.id)}
          aria-current={page === l.id ? 'page' : undefined}
          className={`text-left px-3 py-2 rounded-lg text-xs font-semibold transition-colors ${
            page === l.id
              ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/25'
              : 'text-slate-400 hover:text-white hover:bg-white/5 border border-transparent'
          }`}
        >
          {l.label}
        </button>
      ))}
    </nav>
  );
}

function MobileNav({ page, onNavigate }: { page: Page; onNavigate: (p: Page) => void }) {
  return (
    <nav aria-label="Workspace mobile" className="lg:hidden flex gap-1 overflow-x-auto pb-2 -mx-1 px-1">
      {WORKSPACE_NAV.map((l) => (
        <button
          key={l.id}
          onClick={() => onNavigate(l.id)}
          className={`px-3 py-1.5 rounded-lg text-[11px] font-semibold whitespace-nowrap ${
            page === l.id ? 'bg-cyan-500/15 text-cyan-300' : 'text-slate-400 hover:text-white'
          }`}
        >
          {l.label}
        </button>
      ))}
    </nav>
  );
}

function PublicHeader({ onLogin, onSignup }: {
  onLogin: () => void; onSignup: () => void;
}) {
  return (
    <header className="fixed top-0 left-0 right-0 h-16 bg-[#050a14]/80 backdrop-blur-2xl z-50 px-4 sm:px-6 flex items-center justify-between border-b border-white/5">
      <button onClick={() => window.scrollTo({ top: 0 })} className="flex items-center gap-3">
        <div className="w-10 h-10 rounded-xl overflow-hidden shadow-lg shadow-cyan-500/20 ring-1 ring-white/10">
          <img src="/ai-screenx-icon.png" alt="" className="w-full h-full object-cover" />
        </div>
        <div className="flex flex-col text-left">
          <span className="text-lg font-extrabold tracking-tight bg-clip-text text-transparent bg-gradient-to-r from-white via-cyan-100 to-slate-300">
            AI ScreenX
          </span>
          <span className="text-[9px] font-semibold text-muted tracking-widest uppercase -mt-0.5">
            Resume Analysis &amp; Improvement
          </span>
        </div>
      </button>
      <div className="flex items-center gap-2">
        <button onClick={onLogin}
                className="px-4 py-2 rounded-lg text-xs font-bold text-slate-300 hover:text-white hover:bg-white/5">
          Log In
        </button>
        <button onClick={onSignup}
                className="px-4 py-2 rounded-lg bg-gradient-to-r from-cyan-500 to-violet-500 text-xs font-bold text-white hover:opacity-90">
          Sign Up
        </button>
      </div>
    </header>
  );
}

export default function App() {
  const [authed, setAuthed] = useState<boolean | null>(() => (tokenStore.get() ? null : false));
  // null = show landing; 'login' | 'register' = show auth card
  // Auth deep links: /?reset_token=… opens the reset form;
  // /?verify_token=… confirms the email then falls through to login.
  // Params are read once via lazy initializers (no effect setState).
  const [authMode, setAuthMode] = useState<'login' | 'register' | null>(() => {
    if (typeof window === 'undefined') return null;
    const q = new URLSearchParams(window.location.search);
    if (q.get('reset_token')) return 'register'; // AuthPage prefers 'reset' when token present
    if (q.get('verify_token')) return 'login';
    return null;
  });
  const [resetTokenParam, setResetTokenParam] = useState<string | undefined>(() => {
    if (typeof window === 'undefined') return undefined;
    return new URLSearchParams(window.location.search).get('reset_token') ?? undefined;
  });
  const [page, setPage] = useState<Page>('dashboard');
  const [builderSeed, setBuilderSeed] = useState<BuilderSeed | null>(null);
  const [analysisPreselect, setAnalysisPreselect] = useState<LibraryResume | null>(null);
  const [analysisDocPreselect, setAnalysisDocPreselect] = useState<ApplicantResumeDocumentMeta | null>(null);
  const [userName, setUserName] = useState<string>('');

  useEffect(() => {
    if (!tokenStore.get()) return;
    authApi.me()
      .then((u) => { setUserName(u.name); setAuthed(true); })
      .catch(() => { tokenStore.clear(); setAuthed(false); });
  }, []);

  // Confirm email-verification deep links, then strip the query params.
  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const verify = q.get('verify_token');
    if (!q.get('reset_token') && !verify) return;
    window.history.replaceState({}, '', window.location.pathname);
    if (verify) authApi.confirmVerification(verify).catch(() => {});
  }, []);

  // Forced logout when the API rejects the token.
  useEffect(() => {
    const h = () => { tokenStore.clear(); setAuthed(false); setAuthMode(null); };
    window.addEventListener('aiscreenx:unauthorized', h);
    return () => window.removeEventListener('aiscreenx:unauthorized', h);
  }, []);

  const logout = useCallback(() => {
    authApi.logout();
    setAuthed(false);
    setAuthMode(null);
    setPage('dashboard');
    setBuilderSeed(null);
  }, []);

  const navigate = useCallback((p: Page) => {
    setPage(p);
    window.scrollTo({ top: 0 });
  }, []);

  const handleImprove = useCallback(async (ctx: ImproveContext) => {
    // The analyses list doesn't embed documents — resolve the editable
    // document first: generated doc version if present, else the library
    // resume's cached parse.
    let document = ctx.resume?.document ?? null;
    let resumeId = ctx.resume?.id ?? null;
    try {
      if (ctx.documentId != null) {
        const d = await applicantResumeApi.get(ctx.documentId);
        document = d.document;
        resumeId = d.resume_id ?? resumeId;
      } else if (resumeId != null && !document) {
        document = (await libraryApi.get(resumeId)).document ?? null;
      }
    } catch { /* fall through with whatever we have */ }
    setBuilderSeed({
      document,
      file: null,
      resumeId,
      analysis: ctx.analysis,
      sourceAnalysisId: ctx.analysisId,
      kind: 'ai_improved',
      filename: ctx.resume?.filename,
      nonce: ctx.nonce,
    });
    setPage('builder');
    window.scrollTo({ top: 0 });
  }, []);

  const handleAnalyze = useCallback((r: LibraryResume) => {
    setAnalysisDocPreselect(null);
    setAnalysisPreselect(r);
    setPage('analysis');
    window.scrollTo({ top: 0 });
  }, []);

  const handleAnalyzeDoc = useCallback((d: ApplicantResumeDocumentMeta) => {
    setAnalysisPreselect(null);
    setAnalysisDocPreselect(d);
    setPage('analysis');
    window.scrollTo({ top: 0 });
  }, []);

  const handleEditResume = useCallback(async (r: LibraryResume) => {
    // List payloads omit the parsed document — fetch it for the editor.
    let document = r.document ?? null;
    if (!document) {
      try { document = (await libraryApi.get(r.id)).document ?? null; } catch { /* ignore */ }
    }
    setBuilderSeed({
      document,
      file: null,
      resumeId: r.id,
      analysis: null,
      kind: 'manual',
      filename: r.filename,
      nonce: Date.now(),
    });
    setPage('builder');
    window.scrollTo({ top: 0 });
  }, []);

  const handleEditDoc = useCallback((d: ApplicantResumeDocumentMeta) => {
    setBuilderSeed({
      document: d.document,
      resumeId: d.resume_id,
      sourceAnalysisId: d.source_analysis_id,
      kind: 'manual',
      filename: d.filename,
      nonce: Date.now(),
    });
    setPage('builder');
    window.scrollTo({ top: 0 });
  }, []);

  if (authed === null) {
    return (
      <div className="min-h-screen bg-[#050a14] flex items-center justify-center">
        <Loader2 className="w-6 h-6 animate-spin text-cyan-400" />
      </div>
    );
  }

  // ---------- public site: informational landing + auth ----------
  if (!authed) {
    return (
      <div className="min-h-screen text-white font-sans selection:bg-cyan-500/30">
        <PublicHeader onLogin={() => setAuthMode('login')} onSignup={() => setAuthMode('register')} />
        <main className="pt-24 pb-16 px-4 sm:px-6 max-w-[1400px] mx-auto">
          {authMode ? (
            <AuthPage
              key={`${authMode}:${resetTokenParam ?? ''}`}
              initialMode={authMode}
              initialResetToken={resetTokenParam}
              onAuthenticated={() => { setAuthed(true); setAuthMode(null); setResetTokenParam(undefined); setPage('dashboard'); }}
            />
          ) : (
            <LandingPage
              onGetStarted={() => setAuthMode('register')}
              onLogin={() => setAuthMode('login')}
            />
          )}
        </main>
        <footer className="border-t border-white/5 py-6 px-6 text-center">
          <p className="text-[10px] font-medium text-muted tracking-wider">
            AI ScreenX • Deterministic skill matching • Explainable scores •{' '}
            <a href={GITHUB_URL} target="_blank" rel="noopener noreferrer" className="hover:text-slate-400 underline underline-offset-2">
              Source on GitHub
            </a>
          </p>
        </footer>
      </div>
    );
  }

  // ---------- authenticated workspace ----------
  return (
    <div className="min-h-screen text-white font-sans selection:bg-cyan-500/30">
      <header className="fixed top-0 left-0 right-0 h-16 bg-[#050a14]/80 backdrop-blur-2xl z-50 px-4 sm:px-6 flex items-center justify-between border-b border-white/5">
        <button onClick={() => navigate('dashboard')} className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl overflow-hidden shadow-lg shadow-cyan-500/20 ring-1 ring-white/10">
            <img src="/ai-screenx-icon.png" alt="" className="w-full h-full object-cover" />
          </div>
          <div className="flex flex-col text-left">
            <span className="text-lg font-extrabold tracking-tight bg-clip-text text-transparent bg-gradient-to-r from-white via-cyan-100 to-slate-300">
              AI ScreenX
            </span>
            <span className="text-[9px] font-semibold text-muted tracking-widest uppercase -mt-0.5">
              Resume Analysis &amp; Improvement
            </span>
          </div>
        </button>
        <div className="flex items-center gap-3">
          <span className="hidden sm:block text-xs text-slate-400">{userName}</span>
          <a href={GITHUB_URL} target="_blank" rel="noopener noreferrer" aria-label="GitHub"
             className="p-2 rounded-lg text-slate-400 hover:text-white hover:bg-white/5">
            <Github className="w-4 h-4" />
          </a>
          <button onClick={logout} aria-label="Log out"
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold text-slate-400 hover:text-white hover:bg-white/5">
            <LogOut className="w-3.5 h-3.5" /> <span className="hidden sm:inline">Log out</span>
          </button>
        </div>
      </header>

      <main className="pt-24 pb-16 px-4 sm:px-6 max-w-[1400px] mx-auto">
        <MobileNav page={page} onNavigate={navigate} />
        <div className="flex gap-8">
          <WorkspaceNav page={page} onNavigate={navigate} />
          <div className="flex-1 min-w-0">
            {page === 'dashboard' && <Dashboard onNavigate={(p) => navigate(p as Page)} />}
            {page === 'analysis' && (
              <Analysis preselected={analysisPreselect} preselectedDoc={analysisDocPreselect} onImprove={handleImprove} />
            )}
            {page === 'builder' && (
              <Editor seed={builderSeed} onSeedConsumed={() => setBuilderSeed(null)} />
            )}
            {page === 'resumes' && <Resumes onAnalyze={handleAnalyze} onEdit={handleEditResume} />}
            {page === 'documents' && <Documents onEdit={handleEditDoc} onAnalyze={handleAnalyzeDoc} />}
            {page === 'profile' && <Profile />}
            {page === 'settings' && <Settings onLogout={logout} />}
          </div>
        </div>
      </main>

      <footer className="border-t border-white/5 py-6 px-6 text-center">
        <p className="text-[10px] font-medium text-muted tracking-wider">
          AI ScreenX • Deterministic skill matching • Explainable scores •{' '}
          <a href={GITHUB_URL} target="_blank" rel="noopener noreferrer" className="hover:text-slate-400 underline underline-offset-2">
            Source on GitHub
          </a>
        </p>
      </footer>
    </div>
  );
}
