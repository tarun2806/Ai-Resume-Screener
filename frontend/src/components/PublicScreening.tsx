import { useCallback, useEffect, useRef, useState } from 'react';
import {
  FileUp, Loader2, Trash2, ShieldCheck, AlertTriangle, CheckCircle2,
  User, Briefcase, GraduationCap, Wrench, Lightbulb, ChevronDown, BarChart3, Wand2,
} from 'lucide-react';
import { publicApi, consentApi, type PublicScreening, type ConsentState } from '../lib/api';
import { usePublicConfig } from '../hooks/usePublicConfig';

// ---- typed views over the analysis payload (all fields optional: the
// parser only reports what it actually found — nothing is fabricated) ----
interface BreakdownItem { component?: string; key?: string; score?: number; weight?: number }
interface CandidateInfo {
  name?: string | null;
  skills?: string[];
  experience_years?: number | null;
  education?: unknown;
}
interface EvidenceItem { skill?: string; snippet?: string | null }
interface SuggestionItem { tip?: string; impact?: string | number }
interface CategorizedSkills { domain?: string[]; tools?: string[]; soft?: string[] }

const num = (v: unknown): number | null => (typeof v === 'number' && isFinite(v) ? v : null);
const strArr = (v: unknown): string[] =>
  Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [];

function educationText(v: unknown): string | null {
  if (v == null) return null;
  if (Array.isArray(v)) {
    const parts = v.map((e) => (typeof e === 'string' ? e : JSON.stringify(e))).filter(Boolean);
    return parts.length ? parts.join(' · ') : null;
  }
  return String(v);
}

function scoreColor(score: number): string {
  if (score >= 85) return 'text-emerald-400';
  if (score >= 70) return 'text-cyan-300';
  if (score >= 50) return 'text-amber-400';
  return 'text-rose-400';
}

// Display categories banded by score — never hiring decisions or
// predictions of candidate success.
function verdictBadge(score: number) {
  const label = score >= 85 ? 'High Match'
    : score >= 70 ? 'Good Match'
    : score >= 50 ? 'Partial Match'
    : 'Low Match';
  const cls = score >= 85 ? 'bg-emerald-500/10 border-emerald-500/20 text-emerald-300'
    : score >= 70 ? 'bg-cyan-500/10 border-cyan-500/20 text-cyan-300'
    : score >= 50 ? 'bg-amber-500/10 border-amber-500/20 text-amber-300'
    : 'bg-rose-500/10 border-rose-500/20 text-rose-300';
  return <span className={`text-xs font-bold px-3 py-1 rounded-full border ${cls}`}>{label}</span>;
}

function Chip({ children, tone = 'slate' }: { children: React.ReactNode; tone?: 'slate' | 'green' | 'amber' | 'cyan' }) {
  const cls = {
    slate: 'bg-white/5 border-white/10 text-slate-300',
    green: 'bg-emerald-500/10 border-emerald-500/20 text-emerald-300',
    amber: 'bg-amber-500/10 border-amber-500/20 text-amber-300',
    cyan: 'bg-cyan-500/10 border-cyan-500/20 text-cyan-300',
  }[tone];
  return <span className={`text-[11px] px-2 py-0.5 rounded-full border ${cls}`}>{children}</span>;
}

function SectionTitle({ icon: Icon, children }: { icon: React.ElementType; children: React.ReactNode }) {
  return (
    <p className="text-xs font-bold text-slate-300 flex items-center gap-1.5 mb-2">
      <Icon className="w-3.5 h-3.5 text-cyan-400" /> {children}
    </p>
  );
}

export default function PublicScreening({ onImprove }: {
  onImprove?: (file: File, analysis: Record<string, unknown>, screeningId: number) => void;
}) {
  const { uploads_enabled, malware_scanning } = usePublicConfig();
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [jd, setJd] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PublicScreening | null>(null);
  const [history, setHistory] = useState<PublicScreening[]>([]);
  const [clearing, setClearing] = useState(false);
  const [showReasoning, setShowReasoning] = useState(false);
  const [consent, setConsent] = useState<ConsentState | null>(null);
  const [consentBusy, setConsentBusy] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [inputError, setInputError] = useState<string | null>(null);
  const [stage, setStage] = useState(0);

  const analysis = (result?.analysis ?? {}) as Record<string, unknown>;
  const candidate = (analysis.candidate ?? {}) as CandidateInfo;
  const breakdown = (Array.isArray(analysis.score_breakdown) ? analysis.score_breakdown : []) as BreakdownItem[];
  const matched = strArr(analysis.matched_skills);
  const missing = strArr(analysis.missing_skills);
  const preferredAll = strArr(analysis.preferred_skills);
  const preferredMatched = strArr(analysis.preferred_skills_matched);
  const resumeSkills = strArr(candidate.skills);
  const evidence = (Array.isArray(analysis.evidence) ? analysis.evidence : []) as EvidenceItem[];
  const reasoning = strArr(analysis.ai_reasoning);
  const limitations = strArr(analysis.extraction_limitations);
  const categorized = (analysis.categorized_skills ?? {}) as CategorizedSkills;
  const suggestions = (Array.isArray(analysis.suggestions) ? analysis.suggestions : [])
    .map((s) => (typeof s === 'string' ? { tip: s } : (s as SuggestionItem)));
  const expYears = num(candidate.experience_years);
  const reqYears = num(analysis.required_years);
  const reqDegree = typeof analysis.required_degree === 'string' ? analysis.required_degree : null;
  const edu = educationText(candidate.education);
  const confidence = num(analysis.confidence);

  const refreshHistory = useCallback(() => {
    publicApi.list().then(setHistory).catch(() => {});
  }, []);

  useEffect(() => { refreshHistory(); }, [refreshHistory]);

  // Load consent state lazily — only once the visitor actually has data
  // (a screening result or history), so mere page views create no session.
  useEffect(() => {
    if ((result || history.length > 0) && consent === null) {
      consentApi.state().then(setConsent).catch(() => {});
    }
  }, [result, history.length, consent]);

  const setConsentAction = async (purpose: string, action: 'grant' | 'decline' | 'withdraw') => {
    setConsentBusy(`${purpose}:${action}`);
    try {
      setConsent(await consentApi.set(purpose, action));
    } catch {
      setError('Could not update consent preference — please try again.');
    } finally {
      setConsentBusy(null);
    }
  };

  const friendlyError = (e: unknown): string => {
    const ax = e as { response?: { status?: number; data?: { detail?: unknown; message?: unknown } }; code?: string };
    if (ax?.code === 'ECONNABORTED' || ax?.code === 'ETIMEDOUT') return 'Request timed out — please try again.';
    if (ax?.response?.status === 401) return 'Your anonymous session expired — please try again.';
    if (ax?.response?.status === 429) return 'Too many requests — please wait a moment and try again.';
    const d = ax?.response?.data?.detail ?? ax?.response?.data?.message;
    return typeof d === 'string' ? d : 'Screening failed — please try again.';
  };

  const submit = async () => {
    if (!file || loading) return;
    setLoading(true);
    setError(null);
    try {
      const res = await publicApi.screen(file, jd);
      setResult(res);
      setShowReasoning(false);
      refreshHistory();
    } catch (e) {
      setError(friendlyError(e));
    } finally {
      setLoading(false);
    }
  };

  const loadResult = async (id: number) => {
    setError(null);
    try {
      setResult(await publicApi.get(id));
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (e) {
      setError(friendlyError(e));
    }
  };

  const removeResult = async (id: number) => {
    try {
      await publicApi.remove(id);
      if (result?.id === id) setResult(null);
      refreshHistory();
    } catch {
      setError('Delete failed — try again.');
    }
  };

  const clearData = async () => {
    setClearing(true);
    try {
      await publicApi.revoke();
      setResult(null);
      setFile(null);
      setHistory([]);
      if (fileRef.current) fileRef.current.value = '';
    } finally {
      setClearing(false);
    }
  };

  const canSubmit = !!file && !loading && jd.trim().length >= 50;
  const jdLen = jd.trim().length;

  // Honest progress: the backend gives no percentage, so we cycle through
  // real pipeline stages instead of faking a number.
  const STAGES = ['Uploading and parsing document…', 'Extracting skills and experience…', 'Computing match score…'];
  useEffect(() => {
    if (!loading) { setStage(0); return; }
    const t = setInterval(() => setStage((s) => (s + 1) % STAGES.length), 1800);
    return () => clearInterval(t);
  }, [loading]); // eslint-disable-line react-hooks/exhaustive-deps

  const validateFile = (f: File): string | null => {
    const okType = /\.(pdf|docx)$/i.test(f.name) || ['application/pdf', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'].includes(f.type);
    if (!okType) return 'Please choose a PDF or DOCX file.';
    if (f.size > 5 * 1024 * 1024) return 'File is over the 5 MB limit.';
    if (f.size === 0) return 'That file is empty.';
    return null;
  };

  const pickFile = (f: File | null | undefined) => {
    if (!f) return;
    const msg = validateFile(f);
    setInputError(msg);
    if (!msg) {
      setFile(f);
      setError(null);
    }
  };

  return (
    <section className="glass-panel p-8 sm:p-10 space-y-6">
      <div className="flex items-start gap-4">
        <div className="w-12 h-12 rounded-xl bg-cyan-500/10 border border-cyan-500/20 flex items-center justify-center shrink-0">
          <FileUp className="w-6 h-6 text-cyan-400" />
        </div>
        <div>
          <h2 className="text-xl font-bold">Resume–Job Match Analysis</h2>
          <p className="text-sm text-slate-400 mt-1 leading-relaxed">
            Upload your resume and provide a job description to receive a
            detailed compatibility analysis. Everything runs in an isolated
            anonymous session — no account, no email, nothing shared with recruiters.
          </p>
        </div>
      </div>

      {!uploads_enabled ? (
        <p className="text-sm text-amber-300/90 bg-amber-500/10 border border-amber-500/20 rounded-xl px-4 py-3">
          Uploads are temporarily unavailable in this environment.
        </p>
      ) : (
        <>
        {malware_scanning === 'disabled' && (
          <p className="text-sm text-amber-300/90 bg-amber-500/10 border border-amber-500/20 rounded-xl px-4 py-3">
            File scanning is not enabled in this environment — upload only documents you trust.
          </p>
        )}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* Input column */}
          <div className="space-y-3">
            <div
              onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
              onDragLeave={() => setDragOver(false)}
              onDrop={(e) => { e.preventDefault(); setDragOver(false); pickFile(e.dataTransfer.files?.[0]); }}
              className={`rounded-xl transition-colors ${dragOver ? 'ring-2 ring-cyan-400/60 bg-cyan-500/5' : ''}`}
            >
              <label htmlFor="resume-file" className="block">
                <span className="text-xs font-semibold text-slate-400">Resume (PDF or DOCX, max 5 MB)</span>
                <input
                  ref={fileRef}
                  id="resume-file"
                  type="file"
                  accept=".pdf,.docx"
                  onChange={(e) => pickFile(e.target.files?.[0])}
                  aria-describedby="resume-file-hint"
                  className="mt-1 block w-full text-sm text-slate-300 file:mr-3 file:rounded-lg file:border-0 file:bg-cyan-500/15 file:px-3 file:py-2 file:text-xs file:font-semibold file:text-cyan-300 hover:file:bg-cyan-500/25"
                />
              </label>
              <p id="resume-file-hint" className="mt-1 text-[11px] text-muted">
                You can also drag and drop your file here. Nothing is uploaded until you press the button.
              </p>
            </div>
            {file && (
              <p className="text-[11px] text-emerald-400 flex items-center gap-1.5" role="status">
                <CheckCircle2 className="w-3 h-3" /> Selected: {file.name} ({(file.size / 1024 / 1024).toFixed(2)} MB)
              </p>
            )}
            {inputError && (
              <p className="text-[11px] text-rose-400 flex items-center gap-1.5" role="alert">
                <AlertTriangle className="w-3 h-3" /> {inputError}
              </p>
            )}
            <div>
              <label htmlFor="job-description" className="block">
                <span className="text-xs font-semibold text-slate-400">Job description</span>
              </label>
              <textarea
                id="job-description"
                value={jd}
                onChange={(e) => setJd(e.target.value)}
                rows={7}
                placeholder="Paste the job description here (min 50 characters)…"
                aria-describedby="jd-hint"
                className="mt-1 w-full rounded-xl bg-white/5 border border-white/10 px-3 py-2 text-sm text-slate-200 placeholder:text-muted focus:outline-none focus:border-cyan-500/50 resize-y"
              />
              <div className="mt-1 flex items-center justify-between gap-2">
                <p id="jd-hint" className="text-[11px] text-muted">
                  {jdLen > 0 && jdLen < 50
                    ? `${50 - jdLen} more characters needed (minimum 50).`
                    : 'Paste the full posting for the most accurate requirements.'}
                </p>
                <p className="text-[10px] text-muted tabular-nums shrink-0">{jdLen.toLocaleString()} chars</p>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <button
                onClick={submit}
                disabled={!canSubmit}
                aria-busy={loading}
                className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-violet-500 text-sm font-bold text-white hover:opacity-90 transition-opacity disabled:opacity-40 disabled:cursor-not-allowed"
              >
                {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileUp className="w-4 h-4" />}
                {loading ? 'Analyzing…' : result ? 'Start New Analysis' : 'Analyse My Resume'}
              </button>
              {loading && (
                <span className="text-xs text-muted" role="status">
                  {STAGES[stage]}
                </span>
              )}
            </div>
            {error && (
              <div className="flex items-center gap-2 text-xs text-rose-400" role="alert">
                <AlertTriangle className="w-3.5 h-3.5 shrink-0" /> {error}
                {file && !loading && (
                  <button onClick={submit} className="ml-1 underline hover:text-rose-300">Retry</button>
                )}
              </div>
            )}
          </div>

          {/* Result column */}
          <div className="space-y-3">
            {result ? (
              <>
              <div
                className="rounded-xl bg-white/5 border border-white/10 p-5 space-y-4 max-h-[560px] overflow-y-auto"
                aria-live="polite"
              >
                {/* Score header */}
                <div className="flex items-start justify-between gap-3">
                  <div role="img" aria-label={`Overall match score: ${Math.round(result.score)} percent out of 100`}>
                    <p className="text-xs text-muted">Compatibility score</p>
                    <p className={`text-3xl font-black ${scoreColor(result.score)}`}>{Math.round(result.score)}%</p>
                    {confidence != null && confidence >= 90 && (
                      <p className="text-[11px] text-muted mt-0.5">Resume extraction completed</p>
                    )}
                    {confidence != null && confidence < 90 && (
                      <p className="text-[11px] text-amber-300/90 mt-0.5">Partial extraction — some resume content may not have been detected</p>
                    )}
                  </div>
                  <div className="flex flex-col items-end gap-1.5">
                    {verdictBadge(result.score)}
                    <p className="text-[10px] text-muted text-right max-w-[180px]">
                      Screening estimate only — not a prediction of hiring outcome.
                    </p>
                  </div>
                </div>
                {typeof analysis.explanation === 'string' && analysis.explanation && (
                  <p className="text-xs text-slate-400 leading-relaxed">{analysis.explanation}</p>
                )}

                {/* Score breakdown */}
                {breakdown.length > 0 && (
                  <div className="space-y-1.5">
                    <SectionTitle icon={BarChart3}>How the score was calculated</SectionTitle>
                    {breakdown.map((b, i) => {
                      const s = num(b.score) ?? 0;
                      const w = num(b.weight);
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
                            <div
                              className="h-full bg-gradient-to-r from-cyan-500 to-violet-500"
                              style={{ width: `${Math.min(100, Math.max(0, s))}%` }}
                            />
                          </div>
                          <span className="w-8 text-right text-slate-400">{Math.round(s)}</span>
                          {w != null && <span className="w-9 text-right text-muted">{Math.round(w * 100)}%</span>}
                        </div>
                      );
                    })}
                  </div>
                )}

                {/* Extracted profile */}
                <div className="space-y-2.5">
                  <SectionTitle icon={User}>Extracted from your resume</SectionTitle>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                    <div className="rounded-lg bg-white/5 p-2.5">
                      <p className="text-muted mb-0.5">Name</p>
                      <p className="text-slate-200 font-semibold">{candidate.name || 'Not detected'}</p>
                    </div>
                    <div className="rounded-lg bg-white/5 p-2.5">
                      <p className="text-muted mb-0.5 flex items-center gap-1"><Briefcase className="w-3 h-3" />Experience</p>
                      <p className="text-slate-200 font-semibold">
                        {expYears != null ? `${expYears} yrs detected` : 'Not detected'}
                        {reqYears != null && <span className="text-muted font-normal"> · role asks {reqYears}+ yrs</span>}
                      </p>
                    </div>
                    <div className="rounded-lg bg-white/5 p-2.5 sm:col-span-2">
                      <p className="text-muted mb-0.5 flex items-center gap-1"><GraduationCap className="w-3 h-3" />Education</p>
                      <p className="text-slate-200 font-semibold">
                        {edu || 'Not detected'}
                        {reqDegree && <span className="text-muted font-normal"> · role asks: {reqDegree}</span>}
                      </p>
                    </div>
                  </div>
                  {resumeSkills.length > 0 && (
                    <div>
                      <p className="text-[11px] text-muted mb-1">Detected skills ({resumeSkills.length})</p>
                      <div className="flex flex-wrap gap-1.5">
                        {resumeSkills.slice(0, 20).map((s) => <Chip key={s}>{s}</Chip>)}
                        {resumeSkills.length > 20 && <Chip>+{resumeSkills.length - 20} more</Chip>}
                      </div>
                    </div>
                  )}
                </div>

                {/* Job requirements analysis */}
                <div className="space-y-2.5">
                  <SectionTitle icon={Wrench}>Job requirements detected</SectionTitle>
                  {preferredAll.length > 0 && (
                    <div>
                      <p className="text-[11px] text-muted mb-1">Preferred skills</p>
                      <div className="flex flex-wrap gap-1.5">
                        {preferredAll.map((s) => (
                          <Chip key={s} tone={preferredMatched.includes(s) ? 'green' : 'slate'}>
                            {s}{preferredMatched.includes(s) ? ' ✓' : ''}
                          </Chip>
                        ))}
                      </div>
                    </div>
                  )}
                  {(['domain', 'tools', 'soft'] as const).map((k) => {
                    const items = strArr(categorized[k]);
                    if (!items.length) return null;
                    return (
                      <div key={k}>
                        <p className="text-[11px] text-muted mb-1 capitalize">{k === 'soft' ? 'soft skills' : k}</p>
                        <div className="flex flex-wrap gap-1.5">
                          {items.slice(0, 15).map((s) => <Chip key={s}>{s}</Chip>)}
                        </div>
                      </div>
                    );
                  })}
                </div>

                {/* Matched / missing */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {matched.length > 0 && (
                    <div>
                      <p className="text-xs font-semibold text-emerald-400 mb-1">Matched required skills</p>
                      <div className="flex flex-wrap gap-1.5">
                        {matched.map((s) => <Chip key={s} tone="green">{s}</Chip>)}
                      </div>
                    </div>
                  )}
                  {missing.length > 0 && (
                    <div>
                      <p className="text-xs font-semibold text-amber-400 mb-1">Required skills not identified in your resume</p>
                      <div className="flex flex-wrap gap-1.5">
                        {missing.map((s) => <Chip key={s} tone="amber">{s}</Chip>)}
                      </div>
                    </div>
                  )}
                </div>

                {/* Evidence */}
                {evidence.some((e) => e.snippet) && (
                  <div>
                    <SectionTitle icon={CheckCircle2}>Evidence from your resume</SectionTitle>
                    <ul className="space-y-1.5">
                      {evidence.filter((e) => e.snippet).slice(0, 5).map((e, i) => (
                        <li key={i} className="text-[11px] text-slate-400 bg-white/5 rounded-lg px-2.5 py-1.5">
                          <span className="text-cyan-300 font-semibold">{e.skill}:</span> “{e.snippet}”
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Suggestions */}
                {suggestions.length > 0 && (
                  <div>
                    <SectionTitle icon={Lightbulb}>How to improve your score</SectionTitle>
                    <ul className="space-y-1.5">
                      {suggestions.slice(0, 5).map((s, i) => (
                        <li key={i} className="text-xs text-slate-400 flex gap-2">
                          <span className="text-cyan-400 shrink-0">•</span>
                          <span>{s.tip}{s.impact != null && <span className="text-emerald-400/80"> (est. +{s.impact})</span>}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Limitations + reasoning */}
                {limitations.length > 0 && (
                  <div className="flex items-start gap-2 text-[11px] text-muted">
                    <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" />
                    <p>{limitations.join(' ')}</p>
                  </div>
                )}
                {reasoning.length > 0 && (
                  <div>
                    <button
                      onClick={() => setShowReasoning((v) => !v)}
                      aria-expanded={showReasoning}
                      aria-controls="reasoning-panel"
                      className="flex items-center gap-1 text-[11px] text-muted hover:text-slate-300 font-semibold"
                    >
                      <ChevronDown className={`w-3 h-3 transition-transform ${showReasoning ? 'rotate-180' : ''}`} />
                      How matching works
                    </button>
                    {showReasoning && (
                      <ul id="reasoning-panel" className="mt-1.5 space-y-1">
                        {reasoning.map((r, i) => (
                          <li key={i} className="text-[11px] text-muted leading-relaxed">· {r}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </div>
              {onImprove && file && (
                <button
                  onClick={() => onImprove(file, (result.analysis ?? {}) as Record<string, unknown>, result.id)}
                  className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-violet-500/15 border border-violet-500/25 text-xs font-bold text-violet-300 hover:bg-violet-500/25 transition-colors"
                >
                  <Wand2 className="w-3.5 h-3.5" /> Improve My Resume — get suggestions &amp; export a PDF
                </button>
              )}
              </>
            ) : (
              <div className="h-full min-h-[220px] rounded-xl border border-dashed border-white/10 flex flex-col items-center justify-center text-center p-6 space-y-2">
                <ShieldCheck className="w-8 h-8 text-muted" />
                <p className="text-xs text-muted">
                  Your score, extracted profile, skill breakdown, and evidence will appear here.
                </p>
              </div>
            )}
          </div>
        </div>
        </>
      )}

      {/* Session history */}
      {history.length > 0 && (
        <div className="space-y-2">
          <p className="text-xs font-bold text-slate-400" id="history-heading">Recent analyses ({history.length})</p>
          <div className="space-y-1.5" role="list" aria-labelledby="history-heading">
            {history.map((h) => (
              <div key={h.id} role="listitem" className="flex items-center justify-between gap-3 rounded-lg bg-white/5 border border-white/10 px-3 py-2">
                <button onClick={() => loadResult(h.id)} className="flex-1 text-left min-w-0">
                  <p className="text-xs text-slate-300 truncate">{h.filename}</p>
                  <p className="text-[10px] text-muted">
                    {h.created_at ? new Date(h.created_at).toLocaleString() : ''}
                    {h.verdict ? ` · ${h.verdict}` : ''}
                  </p>
                </button>
                <span className={`text-sm font-black ${scoreColor(h.score)}`}>{Math.round(h.score)}%</span>
                <button
                  onClick={() => removeResult(h.id)}
                  aria-label={`Delete screening result for ${h.filename}`}
                  className="p-1.5 rounded-lg text-muted hover:text-rose-400 hover:bg-rose-500/10 transition-colors"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Optional learning contribution */}
      {(result || history.length > 0) && consent && (
        <div className="rounded-xl bg-white/5 border border-white/10 p-5 space-y-3">
          <div>
            <p className="text-sm font-bold text-white">Help improve AI ScreenX? (optional)</p>
            <p className="text-xs text-slate-400 mt-1 leading-relaxed">
              Would you like to voluntarily contribute your resume and job-matching data
              to help improve AI ScreenX? Participation is optional and does not affect
              your screening results. You can change your mind at any time — declining
              or withdrawing removes your contributed data from future datasets.
            </p>
            <p className="text-[11px] text-muted mt-1.5">
              Only de-identified features are shared (detected skills, experience length,
              score signals) — never your name, email, resume text, or filename.
            </p>
          </div>
          <div className="space-y-2">
            {Object.entries(consent.purposes).map(([purpose, desc]) => {
              const st = consent.consents[purpose]?.status;
              return (
                <div key={purpose} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white/5 px-3 py-2.5">
                  <div className="min-w-0">
                    <p className="text-xs font-semibold text-slate-200 capitalize">{purpose.replace('_', ' ')}</p>
                    <p className="text-[11px] text-muted">{desc}</p>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {st === 'granted' ? (
                      <>
                        <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/10 border border-emerald-500/20 text-emerald-300">CONTRIBUTING</span>
                        <button
                          onClick={() => setConsentAction(purpose, 'withdraw')}
                          disabled={consentBusy !== null}
                          className="text-[11px] font-semibold text-slate-400 hover:text-rose-300 px-2 py-1"
                        >Withdraw</button>
                      </>
                    ) : (
                      <>
                        <button
                          onClick={() => setConsentAction(purpose, 'grant')}
                          disabled={consentBusy !== null}
                          className="text-[11px] font-bold px-3 py-1.5 rounded-lg bg-cyan-500/15 border border-cyan-500/25 text-cyan-300 hover:bg-cyan-500/25 disabled:opacity-50"
                        >{consentBusy === `${purpose}:grant` ? 'Saving…' : 'Contribute'}</button>
                        <button
                          onClick={() => setConsentAction(purpose, 'decline')}
                          disabled={consentBusy !== null}
                          className="text-[11px] font-semibold text-muted hover:text-slate-300 px-2 py-1"
                        >No thanks</button>
                      </>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-white/5">
        <p className="text-[11px] text-muted max-w-xl leading-relaxed">
          Your session is isolated and expires automatically. Uploaded resumes
          are stored privately and are never visible to recruiters or other
          visitors. You can delete everything instantly.
        </p>
        <button
          onClick={clearData}
          disabled={clearing}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-500/10 border border-rose-500/20 text-xs font-semibold text-rose-300 hover:bg-rose-500/20 transition-colors disabled:opacity-50"
        >
          {clearing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Trash2 className="w-3.5 h-3.5" />}
          Delete all my data
        </button>
      </div>
    </section>
  );
}
