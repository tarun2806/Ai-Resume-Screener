import { useCallback, useEffect, useRef, useState } from 'react';
import {
  FileUp, Loader2, Download, Eye, RotateCcw, Trash2,
  Plus, ChevronUp, ChevronDown, CheckCircle2, XCircle, Lightbulb,
  AlertTriangle, Wand2, Undo2, Redo2,
} from 'lucide-react';
import {
  applicantResumeApi, profileApi,
  type ApplicantResumeDocumentMeta, type DocumentKind, type ResumeDocument, type ResumeSuggestion,
} from '../lib/api';
import { usePublicConfig } from '../hooks/usePublicConfig';
import { ScannerStatusNote } from './ScannerStatusNote';

export interface BuilderSeed {
  /** Either an uploaded file to parse, or an already-parsed document
   * (e.g. a library resume's cached parse or a saved document version). */
  file?: File | null;
  document?: ResumeDocument | null;
  analysis?: Record<string, unknown> | null;
  /** Library resume this edit is based on (persisted on rendered docs). */
  resumeId?: number | null;
  sourceAnalysisId?: number | null;
  kind?: DocumentKind;
  filename?: string;
  nonce: number;
}

const TEMPLATES = [
  { id: 'ats', label: 'ATS-Friendly', desc: 'Single column, maximum parser compatibility' },
  { id: 'modern', label: 'Modern Professional', desc: 'Clean accent styling, restrained color' },
  { id: 'developer', label: 'Software Developer', desc: 'Monospace accents for technical roles' },
  { id: 'minimal', label: 'Minimal Professional', desc: 'Centered, serif, understated' },
  { id: 'executive', label: 'Experienced Professional', desc: 'Formal serif layout for senior roles' },
] as const;

const SECTION_LABELS: Record<string, string> = {
  summary: 'Summary', skills: 'Skills', experience: 'Experience',
  projects: 'Projects', education: 'Education', certifications: 'Certifications',
};

const SUGGESTION_LABELS: Record<string, string> = {
  reorder_bullets: 'Reorder bullets',
  draft_summary: 'Draft summary',
  add_content_prompt: 'Add evidence (if true)',
  quantify_prompt: 'Quantify outcome',
  section_completion: 'Complete section',
};

const CATEGORY_LABELS: Record<string, string> = {
  missing_information: 'Missing info',
  weak_presentation: 'Weak presentation',
  missing_evidence: 'Missing evidence',
  qualification_gap: 'Qualification gap',
};

const SEVERITY_STYLES: Record<string, string> = {
  high: 'text-rose-300 border-rose-500/30 bg-rose-500/10',
  medium: 'text-amber-300 border-amber-500/30 bg-amber-500/10',
  low: 'text-slate-400 border-white/10 bg-white/5',
};

function bulletsToText(bullets: string[]): string {
  return bullets.join('\n');
}
function textToBullets(text: string): string[] {
  return text.split('\n').map((l) => l.replace(/^[-•*]\s*/, '').trim()).filter(Boolean);
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="text-[10px] font-bold text-muted uppercase tracking-wider">{label}</span>
      <div className="mt-1">{children}</div>
    </label>
  );
}

const inputCls =
  'w-full rounded-lg bg-white/5 border border-white/10 px-2.5 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-cyan-500/50';

function ChipEditor({ items, onChange, placeholder }: {
  items: string[]; onChange: (v: string[]) => void; placeholder: string;
}) {
  const [draft, setDraft] = useState('');
  const add = () => {
    const v = draft.trim();
    if (v && !items.includes(v)) onChange([...items, v]);
    setDraft('');
  };
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {items.map((s) => (
        <span key={s} className="text-[11px] px-2 py-0.5 rounded-full border bg-cyan-500/10 border-cyan-500/20 text-cyan-300 flex items-center gap-1">
          {s}
          <button type="button" aria-label={`Remove ${s}`} onClick={() => onChange(items.filter((x) => x !== s))}
            className="hover:text-rose-300"><XCircle className="w-3 h-3" /></button>
        </span>
      ))}
      <input
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); add(); } }}
        onBlur={add}
        placeholder={placeholder}
        className="text-[11px] bg-transparent border border-dashed border-white/15 rounded-full px-2 py-0.5 text-slate-300 w-36 focus:outline-none focus:border-cyan-500/50"
      />
    </div>
  );
}

function ExperienceCard({ entry, index, total, onChange, onMove, onRemove }: {
  entry: { title: string; subtitle: string; dates: string; bullets: string[] };
  index: number; total: number;
  onChange: (e: typeof entry) => void;
  onMove: (dir: -1 | 1) => void;
  onRemove: () => void;
}) {
  return (
    <div className="rounded-xl bg-white/5 border border-white/10 p-3 space-y-2">
      <div className="flex items-center gap-2">
        <span className="text-[10px] font-bold text-muted">#{index + 1}</span>
        <div className="ml-auto flex gap-1">
          <button type="button" onClick={() => onMove(-1)} disabled={index === 0} aria-label="Move up"
            className="p-1 rounded text-muted hover:text-white disabled:opacity-30"><ChevronUp className="w-3.5 h-3.5" /></button>
          <button type="button" onClick={() => onMove(1)} disabled={index === total - 1} aria-label="Move down"
            className="p-1 rounded text-muted hover:text-white disabled:opacity-30"><ChevronDown className="w-3.5 h-3.5" /></button>
          <button type="button" onClick={onRemove} aria-label="Remove entry"
            className="p-1 rounded text-muted hover:text-rose-400"><Trash2 className="w-3.5 h-3.5" /></button>
        </div>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        <Field label="Title"><input className={inputCls} value={entry.title} onChange={(e) => onChange({ ...entry, title: e.target.value })} /></Field>
        <Field label="Company / subtitle"><input className={inputCls} value={entry.subtitle} onChange={(e) => onChange({ ...entry, subtitle: e.target.value })} /></Field>
        <Field label="Dates"><input className={inputCls} value={entry.dates} placeholder="e.g. Jan 2020 - Present" onChange={(e) => onChange({ ...entry, dates: e.target.value })} /></Field>
      </div>
      <Field label="Bullets (one per line)">
        <textarea
          className={`${inputCls} h-24 resize-y font-mono`}
          value={bulletsToText(entry.bullets)}
          onChange={(e) => onChange({ ...entry, bullets: textToBullets(e.target.value) })}
        />
      </Field>
    </div>
  );
}

export default function ResumeBuilder({ seed, onSeedConsumed }: {
  seed?: BuilderSeed | null;
  onSeedConsumed?: () => void;
}) {
  const { uploads_enabled: uploadsEnabled, malware_scanning } = usePublicConfig();
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  // Undo history: doc is derived from history so every mutation is a
  // committed snapshot; undo/redo just move the index.
  const [history, setHistory] = useState<{ items: ResumeDocument[]; index: number }>({ items: [], index: -1 });
  const doc = history.items[history.index] ?? null;
  const canUndo = history.index > 0;
  const canRedo = history.index < history.items.length - 1;
  const [original, setOriginal] = useState<ResumeDocument | null>(null);
  const [resumeId, setResumeId] = useState<number | null>(null);
  const [sourceAnalysisId, setSourceAnalysisId] = useState<number | null>(null);
  const [docKind, setDocKind] = useState<DocumentKind>('manual');
  const [analysisContext, setAnalysisContext] = useState<Record<string, unknown> | null>(null);
  const [suggestions, setSuggestions] = useState<ResumeSuggestion[]>([]);
  const [sugState, setSugState] = useState<Record<string, 'applied' | 'dismissed'>>({});
  const [sugLoading, setSugLoading] = useState(false);
  const [template, setTemplate] = useState<string>('ats');
  const [busy, setBusy] = useState<'parse' | 'render' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [generated, setGenerated] = useState<ApplicantResumeDocumentMeta[]>([]);
  const [preview, setPreview] = useState<{ id: number; url: string } | null>(null);
  const handledSeed = useRef<number>(-1);
  // Career profile sections — supporting context for suggestions
  // (verified profile facts only; fetched once, failure is non-fatal).
  const profileRef = useRef<Record<string, unknown> | null>(null);
  useEffect(() => {
    profileApi.get().then((p) => { profileRef.current = p.sections; }).catch(() => {});
  }, []);

  const loadSuggestions = useCallback(async (d: ResumeDocument, ctx: Record<string, unknown> | null) => {
    setSugLoading(true);
    try {
      setSuggestions(await applicantResumeApi.suggestions(d, ctx, profileRef.current));
    } catch {
      setSuggestions([]);
    } finally {
      setSugLoading(false);
    }
  }, []);

  const resetDocument = useCallback((d: ResumeDocument) => {
    setHistory({ items: [d], index: 0 });
  }, []);

  const loadDocument = useCallback((d: ResumeDocument, ctx: Record<string, unknown> | null,
                                   rid: number | null, sid: number | null, kind: DocumentKind) => {
    resetDocument(d);
    setOriginal(d);
    setFile(null);
    setResumeId(rid);
    setSourceAnalysisId(sid);
    setDocKind(kind);
    setSugState({});
    setPreview(null);
    loadSuggestions(d, ctx);
    applicantResumeApi.list().then(setGenerated).catch(() => {});
  }, [loadSuggestions, resetDocument]);

  const parseFile = useCallback(async (f: File, ctx: Record<string, unknown> | null,
                                    rid: number | null, sid: number | null, kind: DocumentKind) => {
    setBusy('parse');
    setError(null);
    setNotice(null);
    try {
      const d = await applicantResumeApi.parse(f);
      loadDocument(d, ctx, rid, sid, kind);
      setFile(f);
    } catch (e) {
      const ax = e as { response?: { data?: { detail?: unknown } } };
      const d = ax?.response?.data?.detail;
      setError(typeof d === 'string' ? d : 'Could not parse that file — please try another.');
    } finally {
      setBusy(null);
    }
  }, [loadDocument]);

  // Auto-load when arriving with a seed (library resume, saved document,
  // or file upload from the analysis "Improve" flow).
  useEffect(() => {
    if (seed && seed.nonce !== handledSeed.current) {
      handledSeed.current = seed.nonce;
      const ctx = seed.analysis ?? null;
      const kind = seed.kind ?? 'manual';
      setAnalysisContext(ctx);
      if (seed.document) {
        loadDocument(seed.document, ctx, seed.resumeId ?? null,
                     seed.sourceAnalysisId ?? null, kind);
        setFile(seed.file ?? null);
      } else if (seed.file) {
        parseFile(seed.file, ctx, seed.resumeId ?? null,
                  seed.sourceAnalysisId ?? null, kind);
      }
      onSeedConsumed?.();
      setTimeout(() => document.getElementById('resume-builder')?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 100);
    }
  }, [seed, parseFile, loadDocument, onSeedConsumed]);

  useEffect(() => { applicantResumeApi.list().then(setGenerated).catch(() => {}); }, []);

  // Every edit commits a new snapshot (capped at 50) so undo/redo can
  // walk the history; edits after an undo drop the redo tail.
  const commit = (next: ResumeDocument) => {
    setHistory((h) => {
      const items = [...h.items.slice(0, h.index + 1), next].slice(-50);
      return { items, index: items.length - 1 };
    });
  };
  const update = (patch: Partial<ResumeDocument>) => {
    if (doc) commit({ ...doc, ...patch });
  };
  const undo = () => setHistory((h) => (h.index > 0 ? { ...h, index: h.index - 1 } : h));
  const redo = () => setHistory((h) =>
    (h.index < h.items.length - 1 ? { ...h, index: h.index + 1 } : h));

  // Live preview: re-render the server-side HTML template (debounced) so
  // edits are reflected without generating a PDF.
  const [liveHtml, setLiveHtml] = useState<string | null>(null);
  useEffect(() => {
    if (!doc) { setLiveHtml(null); return; }
    let cancelled = false;
    const t = setTimeout(() => {
      applicantResumeApi.previewHtml(doc, template)
        .then((html) => { if (!cancelled) setLiveHtml(html); })
        .catch(() => { if (!cancelled) setLiveHtml(null); });
    }, 400);
    return () => { cancelled = true; clearTimeout(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [history, template]);

  const applySuggestion = (s: ResumeSuggestion) => {
    if (!doc) return;
    if (s.kind === 'reorder_bullets' && typeof s.field_path === 'string') {
      const m = /^experience\[(\d+)\]\.bullets$/.exec(s.field_path);
      if (m && Array.isArray(s.proposed)) {
        const i = Number(m[1]);
        const exp = [...doc.experience];
        if (exp[i]) {
          exp[i] = { ...exp[i], bullets: s.proposed as string[] };
          update({ experience: exp });
          setSugState((st) => ({ ...st, [s.id]: 'applied' }));
          return;
        }
      }
    }
    if (s.kind === 'draft_summary' && typeof s.proposed === 'string') {
      update({ summary: s.proposed });
      setSugState((st) => ({ ...st, [s.id]: 'applied' }));
      return;
    }
  };

  const refreshSuggestions = () => {
    if (doc) {
      setSugState({});
      loadSuggestions(doc, analysisContext);
    }
  };

  const renderPdf = async (): Promise<{ id: number; url: string } | null> => {
    if (!doc || busy) return null;
    setBusy('render');
    setError(null);
    try {
      const meta = await applicantResumeApi.render(doc, template, {
        resumeId, sourceAnalysisId, kind: docKind,
      });
      const blob = await applicantResumeApi.downloadBlob(meta.id);
      const url = URL.createObjectURL(blob);
      setGenerated((g) => [meta, ...g.filter((x) => x.id !== meta.id)]);
      return { id: meta.id, url };
    } catch {
      setError('PDF generation failed — please try again.');
      return null;
    } finally {
      setBusy(null);
    }
  };

  const previewPdf = async () => {
    const r = await renderPdf();
    if (r) {
      setPreview((p) => { if (p) URL.revokeObjectURL(p.url); return r; });
    }
  };

  const downloadPdf = async () => {
    const r = preview ?? await renderPdf();
    if (!r) return;
    const a = document.createElement('a');
    a.href = r.url;
    a.download = generated.find((g) => g.id === r.id)?.filename ?? 'resume.pdf';
    a.click();
  };

  if (!uploadsEnabled) {
    return (
      <section id="resume-builder" className="glass-panel p-8 sm:p-10 space-y-4">
        <h2 className="text-xl font-bold">Resume Improvement &amp; PDF Export</h2>
        <p className="text-sm text-amber-300/90">Uploads are temporarily unavailable in this environment.</p>
      </section>
    );
  }

  return (
    <section id="resume-builder" className="glass-panel p-8 sm:p-10 space-y-6">
      <div className="flex items-start gap-4">
        <div className="w-12 h-12 rounded-xl bg-violet-500/10 border border-violet-500/20 flex items-center justify-center shrink-0">
          <Wand2 className="w-6 h-6 text-violet-400" />
        </div>
        <div>
          <h2 className="text-xl font-bold">AI Resume Improvement &amp; PDF Export</h2>
          <p className="text-sm text-slate-400 mt-1 leading-relaxed">
            Upload your resume to get an editable document, review AI suggestions,
            choose a template, and download a professional PDF. Every suggestion
            is a draft — nothing is added to your resume unless you approve it,
            and the engine never invents experience, dates, or credentials.
          </p>
        </div>
      </div>

      {!doc ? (
        <div className="space-y-3">
          <ScannerStatusNote malware_scanning={malware_scanning} />
          <label htmlFor="builder-resume" className="block">
            <span className="text-xs font-semibold text-slate-400">Resume (PDF or DOCX, max 5 MB)</span>
            <input
              ref={fileRef}
              id="builder-resume"
              type="file"
              accept=".pdf,.docx"
              onChange={(e) => { const f = e.target.files?.[0]; if (f) parseFile(f, analysisContext, resumeId, sourceAnalysisId, docKind); }}
              className="mt-1 block w-full text-sm text-slate-300 file:mr-3 file:rounded-lg file:border-0 file:bg-violet-500/15 file:px-3 file:py-2 file:text-xs file:font-semibold file:text-violet-300 hover:file:bg-violet-500/25"
            />
          </label>
          <p className="text-[11px] text-muted">
            Tip: run a screening first, then use “Improve My Resume” on the result
            to get suggestions tailored to that job description.
          </p>
          {busy === 'parse' && (
            <p className="text-xs text-muted flex items-center gap-2" role="status">
              <Loader2 className="w-3.5 h-3.5 animate-spin" /> Parsing your resume…
            </p>
          )}
        </div>
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-5 gap-5">
          {/* Editor */}
          <div className="xl:col-span-3 space-y-4">
            {doc.incomplete_sections.length > 0 && (
              <div className="flex items-start gap-2 text-[11px] text-amber-300/90 bg-amber-500/10 border border-amber-500/20 rounded-xl px-3 py-2.5">
                <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" />
                <p>
                  Some sections couldn't be detected: {doc.incomplete_sections.map((s) => SECTION_LABELS[s] ?? s).join(', ')}.
                  You can fill them in manually — the PDF will only include what you enter.
                </p>
              </div>
            )}

            <div className="rounded-xl bg-white/5 border border-white/10 p-4 space-y-3">
              <div className="flex items-center justify-between">
                <p className="text-xs font-bold text-slate-300">Contact</p>
                <div className="flex items-center gap-2">
                  <button type="button" onClick={undo} disabled={!canUndo}
                    className="text-[10px] font-semibold text-muted hover:text-slate-300 flex items-center gap-1 disabled:opacity-30 disabled:hover:text-muted">
                    <Undo2 className="w-3 h-3" /> Undo
                  </button>
                  <button type="button" onClick={redo} disabled={!canRedo}
                    className="text-[10px] font-semibold text-muted hover:text-slate-300 flex items-center gap-1 disabled:opacity-30 disabled:hover:text-muted">
                    <Redo2 className="w-3 h-3" /> Redo
                  </button>
                  <button onClick={() => { if (original) commit(original); setSugState({}); loadSuggestions(original!, analysisContext); }}
                    className="text-[10px] font-semibold text-muted hover:text-slate-300 flex items-center gap-1">
                    <RotateCcw className="w-3 h-3" /> Restore original parse
                  </button>
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <Field label="Name"><input className={inputCls} value={doc.name ?? ''} onChange={(e) => update({ name: e.target.value || null })} /></Field>
                <Field label="Location"><input className={inputCls} value={doc.location ?? ''} onChange={(e) => update({ location: e.target.value || null })} /></Field>
                <Field label="Email"><input className={inputCls} value={doc.email ?? ''} onChange={(e) => update({ email: e.target.value || null })} /></Field>
                <Field label="Phone"><input className={inputCls} value={doc.phone ?? ''} onChange={(e) => update({ phone: e.target.value || null })} /></Field>
              </div>
              <Field label="Links">
                <div className="space-y-1.5">
                  {doc.links.map((l, i) => (
                    <div key={i} className="flex gap-1.5">
                      <input className={`${inputCls} w-28`} value={l.label} placeholder="Label"
                        onChange={(e) => update({ links: doc.links.map((x, j) => j === i ? { ...x, label: e.target.value } : x) })} />
                      <input className={inputCls} value={l.url} placeholder="https://…"
                        onChange={(e) => update({ links: doc.links.map((x, j) => j === i ? { ...x, url: e.target.value } : x) })} />
                      <button type="button" aria-label="Remove link" onClick={() => update({ links: doc.links.filter((_, j) => j !== i) })}
                        className="p-1.5 text-muted hover:text-rose-400"><Trash2 className="w-3.5 h-3.5" /></button>
                    </div>
                  ))}
                  <button type="button" onClick={() => update({ links: [...doc.links, { label: 'Link', url: '' }] })}
                    className="text-[10px] font-semibold text-cyan-400 hover:text-cyan-300 flex items-center gap-1">
                    <Plus className="w-3 h-3" /> Add link
                  </button>
                </div>
              </Field>
            </div>

            <div className="rounded-xl bg-white/5 border border-white/10 p-4">
              <Field label="Professional summary">
                <textarea className={`${inputCls} h-20 resize-y`} value={doc.summary}
                  onChange={(e) => update({ summary: e.target.value })} />
              </Field>
            </div>

            <div className="rounded-xl bg-white/5 border border-white/10 p-4">
              <p className="text-xs font-bold text-slate-300 mb-2">Skills</p>
              <ChipEditor items={doc.skills} onChange={(skills) => update({ skills })} placeholder="Add skill + Enter" />
            </div>

            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <p className="text-xs font-bold text-slate-300">Experience</p>
                <button type="button" onClick={() => update({ experience: [...doc.experience, { title: '', subtitle: '', dates: '', bullets: [] }] })}
                  className="text-[10px] font-semibold text-cyan-400 hover:text-cyan-300 flex items-center gap-1">
                  <Plus className="w-3 h-3" /> Add
                </button>
              </div>
              {doc.experience.map((e, i) => (
                <ExperienceCard key={i} entry={e} index={i} total={doc.experience.length}
                  onChange={(ne) => update({ experience: doc.experience.map((x, j) => j === i ? ne : x) })}
                  onMove={(dir) => {
                    const arr = [...doc.experience];
                    const j = i + dir;
                    if (j < 0 || j >= arr.length) return;
                    [arr[i], arr[j]] = [arr[j], arr[i]];
                    update({ experience: arr });
                  }}
                  onRemove={() => update({ experience: doc.experience.filter((_, j) => j !== i) })}
                />
              ))}
              {doc.experience.length === 0 && <p className="text-[11px] text-muted">No experience entries — add one above if applicable.</p>}
            </div>

            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <p className="text-xs font-bold text-slate-300">Projects</p>
                <button type="button" onClick={() => update({ projects: [...doc.projects, { name: '', description: '', dates: '', bullets: [], link: '' }] })}
                  className="text-[10px] font-semibold text-cyan-400 hover:text-cyan-300 flex items-center gap-1">
                  <Plus className="w-3 h-3" /> Add
                </button>
              </div>
              {doc.projects.map((p, i) => (
                <div key={i} className="rounded-xl bg-white/5 border border-white/10 p-3 space-y-2">
                  <div className="flex items-center gap-2">
                    <span className="text-[10px] font-bold text-muted">#{i + 1}</span>
                    <button type="button" aria-label="Remove project" onClick={() => update({ projects: doc.projects.filter((_, j) => j !== i) })}
                      className="ml-auto p-1 rounded text-muted hover:text-rose-400"><Trash2 className="w-3.5 h-3.5" /></button>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    <Field label="Name"><input className={inputCls} value={p.name} onChange={(e) => update({ projects: doc.projects.map((x, j) => j === i ? { ...x, name: e.target.value } : x) })} /></Field>
                    <Field label="Link"><input className={inputCls} value={p.link} onChange={(e) => update({ projects: doc.projects.map((x, j) => j === i ? { ...x, link: e.target.value } : x) })} /></Field>
                  </div>
                  <Field label="Description"><input className={inputCls} value={p.description} onChange={(e) => update({ projects: doc.projects.map((x, j) => j === i ? { ...x, description: e.target.value } : x) })} /></Field>
                  <Field label="Bullets (one per line)">
                    <textarea className={`${inputCls} h-16 resize-y`} value={bulletsToText(p.bullets)}
                      onChange={(e) => update({ projects: doc.projects.map((x, j) => j === i ? { ...x, bullets: textToBullets(e.target.value) } : x) })} />
                  </Field>
                </div>
              ))}
            </div>

            <div className="rounded-xl bg-white/5 border border-white/10 p-4 space-y-3">
              <div className="flex items-center justify-between">
                <p className="text-xs font-bold text-slate-300">Education</p>
                <button type="button" onClick={() => update({ education: [...doc.education, { degree: '', institution: '', year: '', raw: '' }] })}
                  className="text-[10px] font-semibold text-cyan-400 hover:text-cyan-300 flex items-center gap-1">
                  <Plus className="w-3 h-3" /> Add
                </button>
              </div>
              {doc.education.map((ed, i) => (
                <div key={i} className="grid grid-cols-1 sm:grid-cols-4 gap-2 items-end">
                  <Field label="Degree"><input className={inputCls} value={ed.degree ?? ''} onChange={(e) => update({ education: doc.education.map((x, j) => j === i ? { ...x, degree: e.target.value || null } : x) })} /></Field>
                  <Field label="Institution"><input className={`${inputCls} sm:col-span-2`} value={ed.institution ?? ''} onChange={(e) => update({ education: doc.education.map((x, j) => j === i ? { ...x, institution: e.target.value || null } : x) })} /></Field>
                  <Field label="Year"><input className={inputCls} value={ed.year ?? ''} onChange={(e) => update({ education: doc.education.map((x, j) => j === i ? { ...x, year: e.target.value || null } : x) })} /></Field>
                </div>
              ))}
            </div>

            <div className="rounded-xl bg-white/5 border border-white/10 p-4">
              <p className="text-xs font-bold text-slate-300 mb-2">Certifications</p>
              <ChipEditor items={doc.certifications} onChange={(certifications) => update({ certifications })} placeholder="Add certification + Enter" />
            </div>

            <div className="rounded-xl bg-white/5 border border-white/10 p-4">
              <p className="text-xs font-bold text-slate-300 mb-2">Section order</p>
              <div className="flex flex-wrap gap-2">
                {doc.section_order.map((s, i) => (
                  <span key={s} className="text-[11px] px-2 py-1 rounded-lg bg-white/5 border border-white/10 text-slate-300 flex items-center gap-1">
                    {i + 1}. {SECTION_LABELS[s] ?? s}
                    <button type="button" aria-label={`Move ${SECTION_LABELS[s] ?? s} up`} disabled={i === 0}
                      onClick={() => { const o = [...doc.section_order]; [o[i - 1], o[i]] = [o[i], o[i - 1]]; update({ section_order: o }); }}
                      className="text-muted hover:text-white disabled:opacity-30"><ChevronUp className="w-3 h-3" /></button>
                    <button type="button" aria-label={`Move ${SECTION_LABELS[s] ?? s} down`} disabled={i === doc.section_order.length - 1}
                      onClick={() => { const o = [...doc.section_order]; [o[i + 1], o[i]] = [o[i], o[i + 1]]; update({ section_order: o }); }}
                      className="text-muted hover:text-white disabled:opacity-30"><ChevronDown className="w-3 h-3" /></button>
                  </span>
                ))}
              </div>
            </div>
          </div>

          {/* Live preview + suggestions + export */}
          <div className="xl:col-span-2 space-y-4">
            <div className="rounded-xl bg-white/5 border border-white/10 p-4 space-y-2">
              <p className="text-xs font-bold text-slate-300">Live preview</p>
              {liveHtml ? (
                <iframe
                  title="Live resume preview"
                  srcDoc={liveHtml}
                  sandbox=""
                  className="w-full h-[520px] rounded-lg border border-white/10 bg-white"
                />
              ) : (
                <p className="text-[11px] text-muted py-8 text-center">Rendering preview…</p>
              )}
              <p className="text-[10px] text-muted">Updates as you edit — uses the selected template.</p>
            </div>

            <div className="rounded-xl bg-white/5 border border-white/10 p-4 space-y-3">
              <div className="flex items-center justify-between">
                <p className="text-xs font-bold text-slate-300 flex items-center gap-1.5">
                  <Lightbulb className="w-3.5 h-3.5 text-amber-400" /> AI Suggestions
                </p>
                <button onClick={refreshSuggestions} disabled={sugLoading}
                  className="text-[10px] font-semibold text-cyan-400 hover:text-cyan-300 disabled:opacity-50">
                  {sugLoading ? 'Refreshing…' : 'Refresh'}
                </button>
              </div>
              {sugLoading ? (
                <p className="text-[11px] text-muted flex items-center gap-2"><Loader2 className="w-3 h-3 animate-spin" /> Generating…</p>
              ) : suggestions.length === 0 ? (
                <p className="text-[11px] text-muted">No suggestions right now.</p>
              ) : (
                <ul className="space-y-2 max-h-72 overflow-y-auto pr-1">
                  {suggestions.map((s) => {
                    const st = sugState[s.id];
                    const applicable = s.kind === 'reorder_bullets' || s.kind === 'draft_summary';
                    return (
                      <li key={s.id} className={`rounded-lg border px-3 py-2 text-[11px] ${
                        st === 'applied' ? 'bg-emerald-500/5 border-emerald-500/20' :
                        st === 'dismissed' ? 'bg-white/[0.02] border-white/5 opacity-50' :
                        'bg-white/5 border-white/10'}`}>
                        <div className="flex items-center gap-2 mb-1 flex-wrap">
                          <span className="font-bold text-cyan-300">{SUGGESTION_LABELS[s.kind] ?? s.kind}</span>
                          {s.category && CATEGORY_LABELS[s.category] && (
                            <span className="text-[9px] font-bold px-1.5 py-0.5 rounded border border-white/15 text-slate-400 uppercase tracking-wide">
                              {CATEGORY_LABELS[s.category]}
                            </span>
                          )}
                          {s.severity && SEVERITY_STYLES[s.severity] && (
                            <span className={`text-[9px] font-bold px-1.5 py-0.5 rounded border uppercase tracking-wide ${SEVERITY_STYLES[s.severity]}`}>
                              {s.severity}
                            </span>
                          )}
                          {s.skill && <span className="text-muted">· {s.skill}</span>}
                          {s.entry_title && <span className="text-muted truncate">· {s.entry_title}</span>}
                          <span className="ml-auto flex gap-1">
                            {applicable && st !== 'applied' && (
                              <button onClick={() => applySuggestion(s)}
                                className="text-[10px] font-bold px-2 py-0.5 rounded bg-emerald-500/15 border border-emerald-500/25 text-emerald-300 hover:bg-emerald-500/25">
                                Apply
                              </button>
                            )}
                            {st !== 'dismissed' && st !== 'applied' && (
                              <button onClick={() => setSugState((x) => ({ ...x, [s.id]: 'dismissed' }))}
                                className="text-[10px] font-semibold px-2 py-0.5 rounded text-muted hover:text-slate-300">
                                Dismiss
                              </button>
                            )}
                            {st === 'applied' && <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />}
                          </span>
                        </div>
                        <p className="text-slate-400 leading-relaxed">{s.rationale}</p>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>

            <div className="rounded-xl bg-white/5 border border-white/10 p-4 space-y-3">
              <p className="text-xs font-bold text-slate-300">Template</p>
              <div className="grid grid-cols-1 gap-1.5">
                {TEMPLATES.map((t) => (
                  <button key={t.id} onClick={() => setTemplate(t.id)} aria-pressed={template === t.id}
                    className={`text-left rounded-lg border px-3 py-2 transition-colors ${
                      template === t.id ? 'bg-violet-500/10 border-violet-500/30' : 'bg-white/5 border-white/10 hover:bg-white/10'}`}>
                    <p className="text-[11px] font-bold text-white">{t.label}</p>
                    <p className="text-[10px] text-muted">{t.desc}</p>
                  </button>
                ))}
              </div>
              <div className="flex gap-2 pt-1">
                <button onClick={previewPdf} disabled={busy !== null}
                  className="flex-1 flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-[11px] font-bold text-slate-200 hover:bg-white/10 disabled:opacity-50">
                  {busy === 'render' ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Eye className="w-3.5 h-3.5" />} Preview PDF
                </button>
                <button onClick={downloadPdf} disabled={busy !== null}
                  className="flex-1 flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-gradient-to-r from-violet-500 to-cyan-500 text-[11px] font-bold text-white hover:opacity-90 disabled:opacity-50">
                  <Download className="w-3.5 h-3.5" /> Download PDF
                </button>
              </div>
              {preview && (
                <iframe
                  title="Resume PDF preview"
                  src={preview.url}
                  className="w-full h-96 rounded-lg border border-white/10 bg-white"
                />
              )}
              {file && <p className="text-[10px] text-muted">Source: {file.name} — your original upload is never modified.</p>}
            </div>

            {generated.length > 0 && (
              <div className="rounded-xl bg-white/5 border border-white/10 p-4 space-y-2">
                <p className="text-xs font-bold text-slate-300">Generated documents</p>
                <ul className="space-y-1.5 max-h-40 overflow-y-auto">
                  {generated.map((g) => (
                    <li key={g.id} className="flex items-center gap-2 text-[11px]">
                      <FileUp className="w-3 h-3 text-muted shrink-0" />
                      <span className="text-slate-300 truncate flex-1">{g.filename}</span>
                      <button onClick={async () => {
                        try {
                          const blob = await applicantResumeApi.downloadBlob(g.id);
                          const url = URL.createObjectURL(blob);
                          setPreview((p) => { if (p) URL.revokeObjectURL(p.url); return { id: g.id, url }; });
                        } catch { setError('Could not load that document.'); }
                      }} className="text-cyan-400 hover:text-cyan-300 font-semibold">Preview</button>
                      <button onClick={async () => {
                        try {
                          const blob = await applicantResumeApi.downloadBlob(g.id);
                          const url = URL.createObjectURL(blob);
                          const a = document.createElement('a');
                          a.href = url; a.download = g.filename; a.click();
                          URL.revokeObjectURL(url);
                        } catch { setError('Download failed.'); }
                      }} className="text-violet-300 hover:text-violet-200 font-semibold">Download</button>
                      <button onClick={async () => { await applicantResumeApi.remove(g.id).catch(() => {}); setGenerated((x) => x.filter((y) => y.id !== g.id)); }}
                        aria-label={`Delete ${g.filename}`}
                        className="text-muted hover:text-rose-400"><Trash2 className="w-3 h-3" /></button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>
      )}

      {error && <p className="text-xs text-rose-400 flex items-center gap-1.5" role="alert"><AlertTriangle className="w-3.5 h-3.5" />{error}</p>}
      {notice && <p className="text-xs text-emerald-400 flex items-center gap-1.5"><CheckCircle2 className="w-3.5 h-3.5" />{notice}</p>}
    </section>
  );
}
