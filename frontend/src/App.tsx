import { useEffect, useState } from 'react';
import { Sparkles, LogOut, User as UserIcon, ShieldCheck, Github } from 'lucide-react';
import LandingPage from './components/LandingPage';
import CandidatePortal from './pages/CandidatePortal';
import RecruiterDashboard from './pages/RecruiterDashboard';
import { authApi, tokenStore } from './lib/api';
import type { User } from './lib/api';

const GITHUB_URL = 'https://github.com/tarun2806/Ai-Resume-Screener';

const NAV_LINKS = [
  { label: 'Home', href: '#home' },
  { label: 'Resume Screening', href: '#screening' },
  { label: 'Recruiter Demo', href: '#recruiter-demo' },
  { label: 'How It Works', href: '#how-it-works' },
  { label: 'About', href: '#about' },
];

function PublicNav() {
  return (
    <nav aria-label="Primary" className="hidden md:flex items-center gap-1">
      {NAV_LINKS.map((l) => (
        <a
          key={l.href}
          href={l.href}
          className="px-3 py-1.5 rounded-lg text-xs font-semibold text-slate-400 hover:text-white hover:bg-white/5 transition-colors"
        >
          {l.label}
        </a>
      ))}
      <a
        href={GITHUB_URL}
        target="_blank"
        rel="noopener noreferrer"
        className="ml-1 flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold text-slate-400 hover:text-white hover:bg-white/5 transition-colors"
      >
        <Github className="w-3.5 h-3.5" />
        GitHub
      </a>
    </nav>
  );
}

function App() {
  const [user, setUser] = useState<User | null>(null);
  const [booting, setBooting] = useState(() => !!tokenStore.get());

  useEffect(() => {
    if (!tokenStore.get()) return;
    authApi.me()
      .then(setUser)
      .catch(() => tokenStore.clear())
      .finally(() => setBooting(false));
  }, []);

  const logout = () => {
    tokenStore.clear();
    setUser(null);
  };

  return (
    <div className="min-h-screen text-white font-sans selection:bg-cyan-500/30">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[100] focus:px-4 focus:py-2 focus:rounded-lg focus:bg-cyan-500 focus:text-white focus:text-sm focus:font-bold"
      >
        Skip to content
      </a>
      <header className="fixed top-0 left-0 right-0 h-16 bg-[#050a14]/80 backdrop-blur-2xl z-50 px-4 sm:px-6 flex items-center justify-between border-b border-white/5">
        <a href="#home" className="flex items-center gap-3" aria-label="AI ScreenX — home">
          <div className="w-10 h-10 bg-gradient-to-br from-cyan-400 to-violet-500 rounded-xl flex items-center justify-center shadow-lg shadow-cyan-500/20">
            <Sparkles className="w-5 h-5 text-white" />
          </div>
          <div className="flex flex-col">
            <span className="text-lg font-extrabold tracking-tight bg-clip-text text-transparent bg-gradient-to-r from-white via-cyan-100 to-slate-300">
              AI ScreenX
            </span>
            <span className="text-[9px] font-semibold text-muted tracking-widest uppercase -mt-0.5">
              Intelligent ATS
            </span>
          </div>
        </a>

        {!user && (
          <>
            <PublicNav />
            {/* Mobile nav: horizontally scrollable compact links */}
            <nav aria-label="Primary mobile" className="md:hidden flex items-center gap-0.5 overflow-x-auto max-w-[55vw]">
              {NAV_LINKS.map((l) => (
                <a
                  key={l.href}
                  href={l.href}
                  className="px-2 py-1.5 rounded-lg text-[11px] font-semibold text-slate-400 hover:text-white whitespace-nowrap"
                >
                  {l.label}
                </a>
              ))}
              <a
                href={GITHUB_URL}
                target="_blank"
                rel="noopener noreferrer"
                aria-label="AI ScreenX on GitHub"
                className="px-2 py-1.5 text-slate-400 hover:text-white"
              >
                <Github className="w-4 h-4" />
              </a>
            </nav>
          </>
        )}

        {user && (
          <div className="flex items-center gap-3">
            <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-lg bg-white/5 border border-white/5">
              <UserIcon className="w-3.5 h-3.5 text-cyan-400" />
              <span className="text-xs font-medium text-slate-300">{user.name}</span>
              <span className="text-[9px] font-bold uppercase tracking-wider text-violet-400 flex items-center gap-1">
                {user.role === 'admin' && <ShieldCheck className="w-3 h-3" />}{user.role}
              </span>
            </div>
            <button
              onClick={logout}
              className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-white/5 border border-white/5 text-xs font-medium text-slate-400 hover:text-white hover:bg-white/10 transition-all"
            >
              <LogOut className="w-3.5 h-3.5" />
              Sign out
            </button>
          </div>
        )}
      </header>

      <main id="main-content" className="pt-24 pb-16 px-4 sm:px-6 max-w-[1400px] mx-auto">
        {booting ? (
          <div className="flex justify-center py-32" role="status" aria-label="Loading">
            <div className="w-10 h-10 border-2 border-cyan-500/20 border-t-cyan-500 rounded-full animate-spin" />
          </div>
        ) : !user ? (
          <LandingPage />
        ) : user.role === 'candidate' ? (
          <CandidatePortal />
        ) : (
          <RecruiterDashboard user={user} />
        )}
      </main>

      <footer className="border-t border-white/5 py-6 px-6 text-center">
        <p className="text-[10px] font-medium text-muted tracking-wider">
          AI ScreenX ATS • Deterministic skill matching • Explainable scores •{' '}
          <a href={GITHUB_URL} target="_blank" rel="noopener noreferrer" className="hover:text-slate-400 underline underline-offset-2">
            Source on GitHub
          </a>
        </p>
      </footer>
    </div>
  );
}

export default App;
