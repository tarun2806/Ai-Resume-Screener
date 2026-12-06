import { useEffect, useState } from 'react';
import {
  Briefcase, Users, BarChart3, Eye, ShieldCheck, Loader2, ChevronRight,
} from 'lucide-react';
import {
  demoApi, type DemoJob, type DemoCandidateSummary, type DemoCandidateDetail,
} from '../lib/api';

interface ScoreComponent { component?: string; key?: string; score?: number; weight?: number }

const asArr = (v: unknown): string[] =>
  Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [];

function scoreColor(score: number): string {
  if (score >= 85) return 'text-emerald-400';
  if (score >= 70) return 'text-cyan-300';
  if (score >= 50) return 'text-amber-400';
  return 'text-rose-400';
}

// Match categories are display bands only — never hiring decisions.
function verdictTone(score: number): string {
  if (score >= 85) return 'bg-emerald-500/10 border-emerald-500/20 text-emerald-300';
  if (score >= 70) return 'bg-cyan-500/10 border-cyan-500/20 text-cyan-300';
  if (score >= 50) return 'bg-amber-500/10 border-amber-500/20 text-amber-300';
  return 'bg-rose-500/10 border-rose-500/20 text-rose-300';
}

function verdictLabel(score: number): string {
  if (score >= 85) return 'High Match';
  if (score >= 70) return 'Good Match';
  if (score >= 50) return 'Partial Match';
  return 'Low Match';
}

function SkillChips({ skills, tone }: { skills?: string[]; tone: 'green' | 'amber' | 'slate' }) {
  const cls = {
    green: 'bg-emerald-500/10 border-emerald-500/20 text-emerald-300',
    amber: 'bg-amber-500/10 border-amber-500/20 text-amber-300',
    slate: 'bg-white/5 border-white/10 text-slate-300',
  }[tone];
  if (!skills?.length) return <span className="text-[11px] text-muted">none detected</span>;
  return (
    <div className="flex flex-wrap gap-1.5">
      {skills.map((s) => <span key={s} className={`text-[11px] px-2 py-0.5 rounded-full border ${cls}`}>{s}</span>)}
    </div>
  );
}

function CandidateRow({ c, selected, onClick }: {
  c: DemoCandidateSummary; selected: boolean; onClick: () => void;
}) {
  return (
    <button
      onClick={onClick}
      aria-pressed={selected}
      className={`w-full text-left rounded-xl border px-4 py-3 transition-colors flex items-center gap-3 ${
        selected ? 'bg-cyan-500/10 border-cyan-500/30' : 'bg-white/5 border-white/10 hover:bg-white/10'}`}
    >
      <div className="flex-1 min-w-0">
        <p className="text-sm font-bold text-white truncate">{c.candidate_name}</p>
        <p className="text-[11px] text-muted truncate">
          {c.location ?? ''} · {c.experience_years != null ? `${c.experience_years} yrs exp` : 'exp n/a'}
        </p>
      </div>
      <div className="text-right shrink-0">
        <p className={`text-lg font-black ${scoreColor(c.score)}`} aria-label={`Match score ${Math.round(c.score)} percent`}>{Math.round(c.score)}%</p>
        <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${verdictTone(c.score)}`}>
          {verdictLabel(c.score)}
        </span>
      </div>
      <ChevronRight className="w-4 h-4 text-muted shrink-0" />
    </button>
  );
}

function CandidateDetail({ job, cand }: { job: DemoJob; cand: DemoCandidateDetail }) {
  const m = (cand.match_result ?? {}) as Record<string, unknown>;
  const breakdown = (Array.isArray(m.score_breakdown) ? m.score_breakdown : []) as ScoreComponent[];
  const suggestions = (Array.isArray(m.suggestions) ? m.suggestions : [])
    .map((s) => (typeof s === 'string' ? { tip: s } : (s as { tip?: string; impact?: string | number })));
  const evidence = (Array.isArray(m.evidence) ? m.evidence : []) as { skill?: string; snippet?: string | null }[];
  const reasoning = asArr(m.ai_reasoning);
  const limitations = asArr(m.extraction_limitations);

  return (
    <div className="rounded-xl bg-white/5 border border-white/10 p-5 space-y-4 max-h-[560px] overflow-y-auto">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-sm font-bold text-white">{cand.candidate_name}</p>
          <p className="text-[11px] text-muted">{cand.candidate_email} · {cand.location}</p>
          {cand.bio && <p className="text-xs text-slate-400 mt-1">{cand.bio}</p>}
        </div>
        <div role="img" aria-label={`Overall match score: ${Math.round(cand.score)} percent out of 100`}>
          <p className={`text-2xl font-black ${scoreColor(cand.score)}`}>{Math.round(cand.score)}%</p>
          <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${verdictTone(cand.score)}`}>
            {verdictLabel(cand.score)}
          </span>
        </div>
      </div>

      {breakdown.length > 0 && (
        <div className="space-y-1.5">
          <p className="text-xs font-bold text-slate-400">Score breakdown</p>
          {breakdown.map((b, i) => {
            const s = typeof b.score === 'number' ? b.score : 0;
            const w = typeof b.weight === 'number' ? b.weight : null;
            return (
              <div key={i} className="flex items-center gap-2 text-xs">
                <span className="w-36 truncate text-slate-400">{b.component ?? b.key}</span>
                <div
                  className="flex-1 h-1.5 rounded-full bg-white/10 overflow-hidden"
                  role="progressbar"
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={Math.round(s)}
                  aria-label={`${b.component ?? b.key ?? 'Score component'}: ${Math.round(s)} out of 100`}
                >
                  <div className="h-full bg-gradient-to-r from-cyan-500 to-violet-500" style={{ width: `${Math.min(100, Math.max(0, s))}%` }} />
                </div>
                <span className="w-8 text-right text-slate-400">{Math.round(s)}</span>
                {w != null && <span className="w-9 text-right text-muted">{Math.round(w * 100)}%</span>}
              </div>
            );
          })}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <p className="text-xs font-semibold text-emerald-400 mb-1">Required skills matched</p>
          <SkillChips skills={asArr(m.matched_skills)} tone="green" />
        </div>
        <div>
          <p className="text-xs font-semibold text-amber-400 mb-1">Required skills not identified</p>
          <SkillChips skills={asArr(m.missing_skills)} tone="amber" />
        </div>
      </div>

      {asArr(m.preferred_skills_matched).length > 0 && (
        <div>
          <p className="text-xs font-semibold text-slate-400 mb-1">Preferred skills matched</p>
          <SkillChips skills={asArr(m.preferred_skills_matched)} tone="slate" />
        </div>
      )}

      {typeof m.explanation === 'string' && m.explanation && (
        <p className="text-xs text-slate-400">{m.explanation}</p>
      )}

      {evidence.some((e) => e.snippet) && (
        <div>
          <p className="text-xs font-bold text-slate-400 mb-1">Evidence</p>
          <ul className="space-y-1">
            {evidence.filter((e) => e.snippet).slice(0, 4).map((e, i) => (
              <li key={i} className="text-[11px] text-slate-400 bg-white/5 rounded-lg px-2.5 py-1.5">
                <span className="text-cyan-300 font-semibold">{e.skill}:</span> “{e.snippet}”
              </li>
            ))}
          </ul>
        </div>
      )}

      {suggestions.length > 0 && (
        <div>
          <p className="text-xs font-bold text-slate-400 mb-1">Improvement suggestions</p>
          <ul className="space-y-1">
            {suggestions.slice(0, 4).map((s, i) => (
              <li key={i} className="text-xs text-slate-400 flex gap-2">
                <span className="text-cyan-400">•</span><span>{s.tip}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {limitations.length > 0 && (
        <p className="text-[11px] text-muted">{limitations.join(' ')}</p>
      )}
      {reasoning.length > 0 && (
        <details className="text-[11px] text-muted">
          <summary className="cursor-pointer font-semibold hover:text-slate-300">How this score was calculated</summary>
          <ul className="mt-1 space-y-1">
            {reasoning.map((r, i) => <li key={i}>· {r}</li>)}
          </ul>
        </details>
      )}
      <p className="text-[10px] text-muted border-t border-white/5 pt-2">
        Sample candidate profile for “{job.title}” — scores computed by the
        real AI ScreenX engine on fabricated resume text. Not real candidate data.
      </p>
    </div>
  );
}

export default function RecruiterDemo() {
  const [jobs, setJobs] = useState<DemoJob[]>([]);
  const [job, setJob] = useState<DemoJob | null>(null);
  const [candidates, setCandidates] = useState<DemoCandidateSummary[]>([]);
  const [detail, setDetail] = useState<DemoCandidateDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    demoApi.jobs()
      .then((j) => { setJobs(j); if (j[0]) selectJob(j[0]); })
      .catch(() => setError('Sample data is temporarily unavailable — please try again later.'))
      .finally(() => setLoading(false));
  }, []);

  const selectJob = async (j: DemoJob) => {
    setJob(j);
    setDetail(null);
    setLoading(true);
    try {
      setCandidates(await demoApi.candidates(j.id));
    } catch {
      setError('Failed to load sample candidates.');
    } finally {
      setLoading(false);
    }
  };

  const selectCandidate = async (c: DemoCandidateSummary) => {
    if (!job) return;
    try {
      setDetail(await demoApi.candidate(job.id, c.id));
    } catch {
      setError('Failed to load candidate detail.');
    }
  };

  return (
    <section className="glass-panel p-8 sm:p-10 space-y-6">
      <div className="flex items-start gap-4">
        <div className="w-12 h-12 rounded-xl bg-violet-500/10 border border-violet-500/20 flex items-center justify-center shrink-0">
          <Briefcase className="w-6 h-6 text-violet-400" />
        </div>
        <div>
          <h2 className="text-xl font-bold">Recruiter Screening</h2>
          <p className="text-sm text-slate-400 mt-1 leading-relaxed">
            Explore how AI ScreenX evaluates candidate resumes against job
            requirements, compares match scores and supports informed
            shortlisting decisions.
          </p>
        </div>
        <span className="ml-auto hidden sm:flex items-center gap-1.5 text-[11px] font-bold px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 shrink-0">
          <Eye className="w-3 h-3" /> READ-ONLY
        </span>
      </div>

      {loading && !job ? (
        <div className="flex items-center gap-2 text-sm text-slate-400 py-8 justify-center">
          <Loader2 className="w-4 h-4 animate-spin" /> Loading sample data…
        </div>
      ) : error && !job ? (
        <p className="text-sm text-rose-400">{error}</p>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {/* Jobs column */}
          <div className="space-y-2">
            <p className="text-xs font-bold text-slate-400 flex items-center gap-1.5"><Briefcase className="w-3.5 h-3.5" /> Job Descriptions</p>
            {jobs.map((j) => (
              <button
                key={j.id}
                onClick={() => selectJob(j)}
                aria-pressed={job?.id === j.id}
                className={`w-full text-left rounded-xl border px-4 py-3 transition-colors ${
                  job?.id === j.id ? 'bg-violet-500/10 border-violet-500/30' : 'bg-white/5 border-white/10 hover:bg-white/10'}`}
              >
                <p className="text-sm font-bold text-white">{j.title}</p>
                <p className="text-[11px] text-muted">{j.location} · {j.application_count} applicants</p>
              </button>
            ))}
          </div>

          {/* Candidates column */}
          <div className="space-y-2">
            <p className="text-xs font-bold text-slate-400 flex items-center gap-1.5"><Users className="w-3.5 h-3.5" /> Candidate Match Results</p>
            {loading ? (
              <div className="flex items-center gap-2 text-xs text-muted py-4"><Loader2 className="w-3.5 h-3.5 animate-spin" /> Scoring…</div>
            ) : candidates.map((c) => (
              <CandidateRow key={c.id} c={c} selected={detail?.id === c.id} onClick={() => selectCandidate(c)} />
            ))}
          </div>

          {/* Detail column */}
          <div className="space-y-2">
            <p className="text-xs font-bold text-slate-400 flex items-center gap-1.5"><BarChart3 className="w-3.5 h-3.5" /> Match Breakdown</p>
            {detail && job ? (
              <CandidateDetail job={job} cand={detail} />
            ) : (
              <div className="rounded-xl border border-dashed border-white/10 min-h-[200px] flex flex-col items-center justify-center text-center p-6 space-y-2">
                <ShieldCheck className="w-7 h-7 text-muted" />
                <p className="text-xs text-muted">Select a candidate to see their compatibility breakdown.</p>
              </div>
            )}
          </div>
        </div>
      )}

      <div className="flex items-start gap-2 text-[11px] text-muted leading-relaxed">
        <ShieldCheck className="w-3.5 h-3.5 mt-0.5 shrink-0 text-emerald-500/70" />
        <p>
          Sample data is used for illustration. Candidate profiles and job
          descriptions are fictional. Scores are produced by the real AI
          ScreenX scoring engine running on fabricated resumes — they
          demonstrate the product, they are not real applicant evaluations.
          This view is strictly read-only: no jobs, candidates, uploads,
          exports, or account actions are possible here.
        </p>
      </div>
    </section>
  );
}
