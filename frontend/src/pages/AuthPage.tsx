import { useState } from 'react';
import { Loader2, LogIn, UserPlus, AlertTriangle, KeyRound, MailCheck } from 'lucide-react';
import { authApi, type AuthTokenResponse } from '../lib/api';

type Mode = 'login' | 'register' | 'forgot' | 'reset';

const inputCls =
  'mt-1 w-full rounded-xl bg-white/5 border border-white/10 px-3 py-2.5 text-sm text-slate-200 focus:outline-none focus:border-cyan-500/50';

export default function AuthPage({ onAuthenticated, initialMode = 'login', initialResetToken }: {
  onAuthenticated: () => void;
  initialMode?: 'login' | 'register';
  initialResetToken?: string;
}) {
  const [mode, setMode] = useState<Mode>(initialResetToken ? 'reset' : initialMode);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [resetToken, setResetToken] = useState(initialResetToken ?? '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [devToken, setDevToken] = useState<string | null>(null);

  const switchMode = (m: Mode) => { setMode(m); setError(null); setNotice(null); setDevToken(null); };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      if (mode === 'register') {
        await authApi.register(email.trim(), password, name.trim());
        onAuthenticated();
      } else if (mode === 'login') {
        await authApi.login(email.trim(), password);
        onAuthenticated();
      } else if (mode === 'forgot') {
        const res: AuthTokenResponse = await authApi.forgotPassword(email.trim());
        setNotice('If that email is registered, a reset link has been sent.');
        if (res.dev_token) setDevToken(res.dev_token);
      } else {
        await authApi.resetPassword(resetToken.trim(), password);
        setNotice('Password updated — you can log in now.');
        setTimeout(() => switchMode('login'), 1200);
      }
    } catch (err) {
      const ax = err as { response?: { status?: number; data?: { detail?: unknown; message?: unknown } } };
      const d = ax?.response?.data?.detail ?? ax?.response?.data?.message;
      if (ax?.response?.status === 409) setError('That email is already registered — try logging in.');
      else if (ax?.response?.status === 401) setError('Invalid email or password.');
      else if (ax?.response?.status === 429) setError('Too many attempts — please wait a moment.');
      else if (ax?.response?.status === 400) setError(typeof d === 'string' ? d : 'Invalid or expired token — request a new reset link.');
      else setError(typeof d === 'string' ? d : 'Something went wrong — please try again.');
    } finally {
      setBusy(false);
    }
  };

  const titles: Record<Mode, string> = {
    login: 'Welcome back',
    register: 'Create your account',
    forgot: 'Reset your password',
    reset: 'Choose a new password',
  };
  const subtitles: Record<Mode, string> = {
    login: 'Log in to access your resume workspace.',
    register: 'Free account — your resumes and analyses stay private to you.',
    forgot: 'Enter your account email and we will send a reset link.',
    reset: 'Paste the reset token from your email and pick a new password.',
  };
  const submitLabel: Record<Mode, string> = {
    login: 'Log in', register: 'Create account',
    forgot: 'Send reset link', reset: 'Update password',
  };

  return (
    <div className="min-h-[70vh] flex items-center justify-center px-4">
      <div className="w-full max-w-md">
        <div className="text-center mb-8">
          <img src="/ai-screenx-icon.png" alt="" className="w-16 h-16 mx-auto rounded-full object-cover ring-1 ring-white/10 mb-4" />
          <h1 className="text-2xl font-extrabold tracking-tight">{titles[mode]}</h1>
          <p className="text-sm text-slate-400 mt-1">{subtitles[mode]}</p>
        </div>

        <form onSubmit={submit} className="glass-panel p-6 sm:p-8 space-y-4">
          {(mode === 'register' || mode === 'forgot' || mode === 'login') && (
            <label className="block">
              <span className="text-xs font-semibold text-slate-400">Email</span>
              <input
                type="email" required value={email} onChange={(e) => setEmail(e.target.value)}
                autoComplete="email"
                className={inputCls}
                placeholder="you@example.com"
              />
            </label>
          )}
          {mode === 'register' && (
            <label className="block">
              <span className="text-xs font-semibold text-slate-400">Full name</span>
              <input
                type="text" required value={name} onChange={(e) => setName(e.target.value)}
                autoComplete="name" maxLength={255}
                className={inputCls}
                placeholder="Jane Doe"
              />
            </label>
          )}
          {(mode === 'login' || mode === 'register' || mode === 'reset') && (
            <label className="block">
              <span className="text-xs font-semibold text-slate-400">Password</span>
              <input
                type="password" required minLength={8} maxLength={128} value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                className={inputCls}
                placeholder="At least 8 characters"
              />
            </label>
          )}
          {mode === 'reset' && (
            <label className="block">
              <span className="text-xs font-semibold text-slate-400">Reset token</span>
              <input
                type="text" required value={resetToken} onChange={(e) => setResetToken(e.target.value)}
                className={`${inputCls} font-mono`}
                placeholder="Token from your reset link"
              />
            </label>
          )}

          {error && (
            <p className="text-xs text-rose-400 flex items-center gap-1.5" role="alert">
              <AlertTriangle className="w-3.5 h-3.5 shrink-0" /> {error}
            </p>
          )}
          {notice && (
            <p className="text-xs text-emerald-400 flex items-center gap-1.5" role="status">
              <MailCheck className="w-3.5 h-3.5 shrink-0" /> {notice}
            </p>
          )}
          {devToken && (
            <p className="text-[11px] text-amber-300/90 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-2 break-all">
              Dev mode — reset token: <code className="font-mono">{devToken}</code>
            </p>
          )}

          <button
            type="submit" disabled={busy}
            className="w-full flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-gradient-to-r from-cyan-500 to-violet-500 text-sm font-bold text-white hover:opacity-90 transition-opacity disabled:opacity-50"
          >
            {busy ? <Loader2 className="w-4 h-4 animate-spin" />
              : mode === 'login' ? <LogIn className="w-4 h-4" />
              : mode === 'register' ? <UserPlus className="w-4 h-4" />
              : <KeyRound className="w-4 h-4" />}
            {submitLabel[mode]}
          </button>
        </form>

        <div className="text-center text-xs text-slate-400 mt-4 space-y-1.5">
          {mode === 'login' && (
            <p>
              <button onClick={() => switchMode('forgot')} className="font-bold text-cyan-400 hover:text-cyan-300">
                Forgot password?
              </button>
            </p>
          )}
          {mode === 'forgot' && (
            <p>
              <button onClick={() => switchMode('reset')} className="font-bold text-cyan-400 hover:text-cyan-300">
                I have a reset token
              </button>
            </p>
          )}
          {(mode === 'login' || mode === 'register' || mode === 'reset') && (
            <p>
              {mode === 'login' ? "Don't have an account? " : mode === 'register' ? 'Already have an account? ' : ''}
              {mode !== 'reset' && (
                <button
                  onClick={() => switchMode(mode === 'login' ? 'register' : 'login')}
                  className="font-bold text-cyan-400 hover:text-cyan-300"
                >
                  {mode === 'login' ? 'Sign up' : 'Log in'}
                </button>
              )}
              {mode === 'reset' && (
                <button onClick={() => switchMode('login')} className="font-bold text-cyan-400 hover:text-cyan-300">
                  Back to log in
                </button>
              )}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
