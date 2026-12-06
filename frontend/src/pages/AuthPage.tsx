import { useState } from 'react';
import { Loader2, LogIn, UserPlus, AlertTriangle } from 'lucide-react';
import { authApi } from '../lib/api';

export default function AuthPage({ onAuthenticated, initialMode = 'login' }: {
  onAuthenticated: () => void;
  initialMode?: 'login' | 'register';
}) {
  const [mode, setMode] = useState<'login' | 'register'>(initialMode);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      if (mode === 'register') {
        await authApi.register(email.trim(), password, name.trim());
      } else {
        await authApi.login(email.trim(), password);
      }
      onAuthenticated();
    } catch (err) {
      const ax = err as { response?: { status?: number; data?: { detail?: unknown; message?: unknown } } };
      const d = ax?.response?.data?.detail ?? ax?.response?.data?.message;
      if (ax?.response?.status === 409) setError('That email is already registered — try logging in.');
      else if (ax?.response?.status === 401) setError('Invalid email or password.');
      else if (ax?.response?.status === 429) setError('Too many attempts — please wait a moment.');
      else setError(typeof d === 'string' ? d : 'Something went wrong — please try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-[70vh] flex items-center justify-center px-4">
      <div className="w-full max-w-md">
        <div className="text-center mb-8">
          <img src="/ai-screenx-icon.png" alt="" className="w-16 h-16 mx-auto rounded-full object-cover ring-1 ring-white/10 mb-4" />
          <h1 className="text-2xl font-extrabold tracking-tight">
            {mode === 'login' ? 'Welcome back' : 'Create your account'}
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            {mode === 'login'
              ? 'Log in to access your resume workspace.'
              : 'Free account — your resumes and analyses stay private to you.'}
          </p>
        </div>

        <form onSubmit={submit} className="glass-panel p-6 sm:p-8 space-y-4">
          {mode === 'register' && (
            <label className="block">
              <span className="text-xs font-semibold text-slate-400">Full name</span>
              <input
                type="text" required value={name} onChange={(e) => setName(e.target.value)}
                autoComplete="name" maxLength={255}
                className="mt-1 w-full rounded-xl bg-white/5 border border-white/10 px-3 py-2.5 text-sm text-slate-200 focus:outline-none focus:border-cyan-500/50"
                placeholder="Jane Doe"
              />
            </label>
          )}
          <label className="block">
            <span className="text-xs font-semibold text-slate-400">Email</span>
            <input
              type="email" required value={email} onChange={(e) => setEmail(e.target.value)}
              autoComplete="email"
              className="mt-1 w-full rounded-xl bg-white/5 border border-white/10 px-3 py-2.5 text-sm text-slate-200 focus:outline-none focus:border-cyan-500/50"
              placeholder="you@example.com"
            />
          </label>
          <label className="block">
            <span className="text-xs font-semibold text-slate-400">Password</span>
            <input
              type="password" required minLength={8} maxLength={128} value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              className="mt-1 w-full rounded-xl bg-white/5 border border-white/10 px-3 py-2.5 text-sm text-slate-200 focus:outline-none focus:border-cyan-500/50"
              placeholder="At least 8 characters"
            />
          </label>

          {error && (
            <p className="text-xs text-rose-400 flex items-center gap-1.5" role="alert">
              <AlertTriangle className="w-3.5 h-3.5 shrink-0" /> {error}
            </p>
          )}

          <button
            type="submit" disabled={busy}
            className="w-full flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-gradient-to-r from-cyan-500 to-violet-500 text-sm font-bold text-white hover:opacity-90 transition-opacity disabled:opacity-50"
          >
            {busy ? <Loader2 className="w-4 h-4 animate-spin" />
              : mode === 'login' ? <LogIn className="w-4 h-4" /> : <UserPlus className="w-4 h-4" />}
            {mode === 'login' ? 'Log in' : 'Create account'}
          </button>
        </form>

        <p className="text-center text-xs text-slate-400 mt-4">
          {mode === 'login' ? "Don't have an account? " : 'Already have an account? '}
          <button
            onClick={() => { setMode(mode === 'login' ? 'register' : 'login'); setError(null); }}
            className="font-bold text-cyan-400 hover:text-cyan-300"
          >
            {mode === 'login' ? 'Sign up' : 'Log in'}
          </button>
        </p>
      </div>
    </div>
  );
}
