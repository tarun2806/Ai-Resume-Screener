import { useState } from 'react';
import { Sparkles, Loader2, AlertTriangle, ArrowLeft } from 'lucide-react';
import { authApi, tokenStore } from '../lib/api';
import type { User } from '../lib/api';

const inputCls =
  'w-full rounded-xl bg-white/5 border border-white/10 px-3 py-2.5 text-sm text-slate-200 placeholder:text-muted focus:outline-none focus:border-cyan-500/50';

export default function AuthPage({ onDone, onCancel }: {
  onDone: (user: User) => void;
  onCancel: () => void;
}) {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [role, setRole] = useState<'candidate' | 'recruiter'>('candidate');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const res = mode === 'login'
        ? await authApi.login({ email, password })
        : await authApi.register({ email, password, name, role });
      tokenStore.set(res.token);
      onDone(res.user);
    } catch (err) {
      const ax = err as { response?: { data?: { detail?: unknown } } };
      const d = ax?.response?.data?.detail;
      setError(typeof d === 'string' ? d : 'Authentication failed — please try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="max-w-md mx-auto glass-panel p-8 space-y-6 animate-slide-up">
      <div className="text-center space-y-2">
        <div className="w-12 h-12 mx-auto rounded-xl bg-gradient-to-br from-cyan-400 to-violet-500 flex items-center justify-center">
          <Sparkles className="w-6 h-6 text-white" />
        </div>
        <h1 className="text-xl font-extrabold">{mode === 'login' ? 'Sign in to AI ScreenX' : 'Create your account'}</h1>
        <p className="text-xs text-muted">
          {mode === 'login'
            ? 'Access your screening workspace — recruiter tools, saved analyses, and team features.'
            : 'Free account for recruiters and candidates. Anonymous screening above needs no account.'}
        </p>
      </div>

      <form onSubmit={submit} className="space-y-3">
        {mode === 'register' && (
          <>
            <input className={inputCls} placeholder="Full name" value={name} required minLength={2}
              onChange={(e) => setName(e.target.value)} autoComplete="name" />
            <div className="grid grid-cols-2 gap-2">
              {(['candidate', 'recruiter'] as const).map((r) => (
                <button key={r} type="button" onClick={() => setRole(r)} aria-pressed={role === r}
                  className={`px-3 py-2.5 rounded-xl text-xs font-bold border transition-colors capitalize ${
                    role === r ? 'bg-cyan-500/15 border-cyan-500/30 text-cyan-300' : 'bg-white/5 border-white/10 text-muted hover:text-slate-300'}`}>
                  {r}
                </button>
              ))}
            </div>
          </>
        )}
        <input className={inputCls} type="email" placeholder="Email address" value={email} required
          onChange={(e) => setEmail(e.target.value)} autoComplete="email" />
        <input className={inputCls} type="password" placeholder="Password (min 8 characters)" value={password}
          required minLength={8} onChange={(e) => setPassword(e.target.value)}
          autoComplete={mode === 'login' ? 'current-password' : 'new-password'} />

        {error && (
          <p className="text-xs text-rose-400 flex items-center gap-1.5" role="alert">
            <AlertTriangle className="w-3.5 h-3.5 shrink-0" />{error}
          </p>
        )}

        <button type="submit" disabled={busy}
          className="w-full flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-gradient-to-r from-cyan-500 to-violet-500 text-sm font-bold text-white hover:opacity-90 transition-opacity disabled:opacity-50">
          {busy && <Loader2 className="w-4 h-4 animate-spin" />}
          {mode === 'login' ? 'Sign in' : 'Create account'}
        </button>
      </form>

      <div className="flex items-center justify-between text-xs">
        <button type="button" onClick={() => { setMode(mode === 'login' ? 'register' : 'login'); setError(null); }}
          className="font-semibold text-cyan-400 hover:text-cyan-300">
          {mode === 'login' ? 'Need an account? Register' : 'Have an account? Sign in'}
        </button>
        <button type="button" onClick={onCancel}
          className="flex items-center gap-1 text-muted hover:text-slate-300">
          <ArrowLeft className="w-3 h-3" /> Back to site
        </button>
      </div>
    </div>
  );
}
