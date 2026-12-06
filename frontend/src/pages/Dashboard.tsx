import { useEffect, useState } from 'react';
import {
  FileText, LineChart, FolderOpen, FileCheck, ArrowRight, Loader2,
} from 'lucide-react';
import { analysesApi, libraryApi, profileApi, applicantResumeApi, authApi,
         type ApplicantAnalysis, type LibraryResume, type ProfileResponse,
         type ApplicantResumeDocumentMeta } from '../lib/api';
import { scoreColor } from '../lib/analysisView';

function Stat({ icon: Icon, label, value, onClick }: {
  icon: React.ElementType; label: string; value: string | number; onClick?: () => void;
}) {
  return (
    <button onClick={onClick} className="block w-full text-left hover:opacity-90 transition-opacity">
      <div className="glass-panel p-5 flex items-center gap-4 h-full">
        <div className="w-10 h-10 rounded-xl bg-cyan-500/10 border border-cyan-500/20 flex items-center justify-center shrink-0">
          <Icon className="w-5 h-5 text-cyan-400" />
        </div>
        <div className="min-w-0">
          <p className="text-2xl font-black text-white tabular-nums">{value}</p>
          <p className="text-[11px] text-muted">{label}</p>
        </div>
      </div>
    </button>
  );
}

export default function Dashboard({ onNavigate }: { onNavigate: (page: string) => void }) {
  const [user, setUser] = useState<{ name: string; email: string } | null>(null);
  const [profile, setProfile] = useState<ProfileResponse | null>(null);
  const [resumes, setResumes] = useState<LibraryResume[]>([]);
  const [analyses, setAnalyses] = useState<ApplicantAnalysis[]>([]);
  const [docs, setDocs] = useState<ApplicantResumeDocumentMeta[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.allSettled([
      authApi.me().then(setUser),
      profileApi.get().then(setProfile),
      libraryApi.list().then(setResumes),
      analysesApi.list().then(setAnalyses),
      applicantResumeApi.list().then(setDocs),
    ]).finally(() => setLoading(false));
  }, []);

  const avg = analyses.length
    ? Math.round(analyses.reduce((a, x) => a + (x.score || 0), 0) / analyses.length)
    : null;
  const recent = analyses.slice(0, 5);

  if (loading) {
    return <div className="flex justify-center py-24"><Loader2 className="w-6 h-6 animate-spin text-cyan-400" /></div>;
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight">
          Welcome{user?.name ? `, ${user.name.split(' ')[0]}` : ''}
        </h1>
        <p className="text-sm text-slate-400 mt-1">Your resume analysis workspace.</p>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <Stat icon={FolderOpen} label="Saved resumes" value={resumes.length} onClick={() => onNavigate('resumes')} />
        <Stat icon={LineChart} label="Analyses run" value={analyses.length} onClick={() => onNavigate('analysis')} />
        <Stat icon={FileCheck} label="Generated versions" value={docs.length} onClick={() => onNavigate('documents')} />
        <Stat icon={FileText} label="Profile completion"
              value={profile ? `${Math.round(profile.completion_pct)}%` : '—'}
              onClick={() => onNavigate('profile')} />
      </div>

      {avg != null && (
        <div className="glass-panel p-4 flex items-center gap-3">
          <p className="text-xs text-muted">Average analysis score</p>
          <p className={`text-lg font-black ${scoreColor(avg)}`}>{avg}%</p>
          <p className="text-[10px] text-muted">descriptive only — based on your {analyses.length} analyses</p>
        </div>
      )}

      {profile && profile.completion_pct < 100 && (
        <div className="glass-panel p-5 flex flex-wrap items-center gap-4">
          <div className="flex-1 min-w-[200px]">
            <p className="text-sm font-bold text-white">Complete your career profile</p>
            <p className="text-xs text-slate-400 mt-0.5">
              {Math.round(profile.completion_pct)}% complete — a fuller profile helps tailor resume improvements.
            </p>
            <div className="mt-2 h-1.5 rounded-full bg-white/10 overflow-hidden">
              <div className="h-full bg-gradient-to-r from-cyan-500 to-violet-500"
                   style={{ width: `${profile.completion_pct}%` }} />
            </div>
          </div>
          <button onClick={() => onNavigate('profile')}
                  className="px-4 py-2 rounded-lg bg-cyan-500/15 border border-cyan-500/25 text-xs font-bold text-cyan-300 hover:bg-cyan-500/25">
            Edit profile
          </button>
        </div>
      )}

      <div className="glass-panel p-5 space-y-3">
        <div className="flex items-center justify-between">
          <p className="text-sm font-bold text-white">Recent analyses</p>
          <button onClick={() => onNavigate('analysis')}
                  className="text-xs font-bold text-cyan-400 hover:text-cyan-300 flex items-center gap-1">
            New analysis <ArrowRight className="w-3 h-3" />
          </button>
        </div>
        {recent.length === 0 ? (
          <p className="text-xs text-muted py-4 text-center">
            No analyses yet — <button onClick={() => onNavigate('analysis')} className="text-cyan-400 font-semibold">run your first one</button>.
          </p>
        ) : (
          <ul className="space-y-1.5">
            {recent.map((a) => (
              <li key={a.id} className="flex items-center gap-3 rounded-lg bg-white/5 px-3 py-2">
                <span className={`text-sm font-black w-12 ${scoreColor(a.score)}`}>{Math.round(a.score)}%</span>
                <span className="text-xs text-slate-300 truncate flex-1">{a.filename ?? 'Document version'}</span>
                <span className="text-[10px] text-muted">{a.created_at ? new Date(a.created_at).toLocaleDateString() : ''}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
