import { useState } from 'react';
import { Loader2, LogOut, Trash2, AlertTriangle } from 'lucide-react';
import { accountApi, authApi } from '../lib/api';

export default function Settings({ onLogout }: { onLogout: () => void }) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const deleteAccount = async () => {
    setBusy(true);
    setError(null);
    try {
      await accountApi.delete();
      authApi.logout();
      onLogout();
    } catch {
      setError('Account deletion failed — please try again or contact support.');
      setBusy(false);
      setConfirming(false);
    }
  };

  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight">Settings</h1>
        <p className="text-sm text-slate-400 mt-1">Account and data management.</p>
      </div>

      <div className="glass-panel p-5 space-y-3">
        <p className="text-sm font-bold text-white">Session</p>
        <button onClick={onLogout}
                className="flex items-center gap-2 px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-xs font-bold text-slate-200 hover:bg-white/10">
          <LogOut className="w-3.5 h-3.5" /> Log out
        </button>
      </div>

      <div className="glass-panel p-5 space-y-3 border-rose-500/20">
        <div className="flex items-start gap-3">
          <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
          <div>
            <p className="text-sm font-bold text-white">Delete account</p>
            <p className="text-xs text-slate-400 mt-1 leading-relaxed">
              Permanently deletes your account, career profile, all uploaded resumes,
              analyses, and generated PDF versions — including stored files.
              This cannot be undone.
            </p>
          </div>
        </div>
        {error && <p className="text-xs text-rose-400">{error}</p>}
        {!confirming ? (
          <button onClick={() => setConfirming(true)}
                  className="flex items-center gap-2 px-4 py-2 rounded-lg bg-rose-500/10 border border-rose-500/25 text-xs font-bold text-rose-300 hover:bg-rose-500/20">
            <Trash2 className="w-3.5 h-3.5" /> Delete my account
          </button>
        ) : (
          <div className="flex items-center gap-3 rounded-xl bg-rose-500/10 border border-rose-500/25 p-4">
            <p className="text-xs text-rose-200 flex-1">
              This permanently deletes everything. Type nothing — just confirm.
            </p>
            <button onClick={deleteAccount} disabled={busy}
                    className="flex items-center gap-2 px-4 py-2 rounded-lg bg-rose-500 text-xs font-bold text-white hover:opacity-90 disabled:opacity-50">
              {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Trash2 className="w-3.5 h-3.5" />}
              Yes, delete everything
            </button>
            <button onClick={() => setConfirming(false)} disabled={busy}
                    className="text-xs font-semibold text-slate-400 hover:text-white">
              Cancel
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
