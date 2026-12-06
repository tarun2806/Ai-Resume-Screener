import { useState } from 'react';
import {
  CheckCircle2, ChevronDown, BarChart3, User, Briefcase, GraduationCap,
  Wrench, Lightbulb, AlertTriangle, Wand2,
} from 'lucide-react';
import type { ApplicantAnalysis } from '../lib/api';
import { num, strArr, educationText, scoreColor } from '../lib/analysisView';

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

export function Chip({ children, tone = 'slate' }: { children: React.ReactNode; tone?: 'slate' | 'green' | 'amber' | 'cyan' }) {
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

/** Presentational analysis result — score, breakdown, evidence, skills,
 * suggestions and limitations. Used by both the analysis page and the
 * analysis history view. */
export default function AnalysisResult({ item, onImprove }: {
  item: ApplicantAnalysis;
  onImprove?: () => void;
}) {
  const [showReasoning, setShowReasoning] = useState(false);
  const analysis = (item.analysis ?? {}) as Record<string, unknown>;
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

  return (
    <div className="space-y-3">
      <div
        className="rounded-xl bg-white/5 border border-white/10 p-5 space-y-4 max-h-[560px] overflow-y-auto"
        aria-live="polite"
      >
        {/* Score header */}
        <div className="flex items-start justify-between gap-3">
          <div role="img" aria-label={`Overall match score: ${Math.round(item.score)} percent out of 100`}>
            <p className="text-xs text-muted">Compatibility score</p>
            <p className={`text-3xl font-black ${scoreColor(item.score)}`}>{Math.round(item.score)}%</p>
            {confidence != null && confidence >= 90 && (
              <p className="text-[11px] text-muted mt-0.5">Resume extraction completed</p>
            )}
            {confidence != null && confidence < 90 && (
              <p className="text-[11px] text-amber-300/90 mt-0.5">Partial extraction — some resume content may not have been detected</p>
            )}
          </div>
          <div className="flex flex-col items-end gap-1.5">
            {verdictBadge(item.score)}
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
      {onImprove && (
        <button
          onClick={onImprove}
          className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-violet-500/15 border border-violet-500/25 text-xs font-bold text-violet-300 hover:bg-violet-500/25 transition-colors"
        >
          <Wand2 className="w-3.5 h-3.5" /> Improve This Resume — get suggestions &amp; export a PDF
        </button>
      )}
    </div>
  );
}
