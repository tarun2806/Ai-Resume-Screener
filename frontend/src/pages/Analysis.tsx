import { useCallback, useEffect, useRef, useState } from 'react';
import {
  FileUp, Loader2, Trash2, AlertTriangle, ChevronDown,
  FilePlus2, Eye,
} from 'lucide-react';
import {
  analysesApi, applicantResumeApi, libraryApi,
  type ApplicantAnalysis, type ApplicantResumeDocumentMeta, type LibraryResume,
} from '../lib/api';
import AnalysisResult from '../components/AnalysisResult';
import { scoreColor } from '../lib/analysisView';
import { usePublicConfig } from '../hooks/usePublicConfig';
import { ScannerStatusNote } from '../components/ScannerStatusNote';

export interface ImproveContext {
  resume?: LibraryResume | null;
  documentId?: number | null;
  analysis: Record<string, unknown>;
  analysisId: number;
  nonce: number;
}

const STAGES = ['Loading resume…', 'Analysing against the job description…', 'Computing match score…'];

export default function Analysis({ preselected, preselectedDoc, onImprove }: {
  preselected?: LibraryResume | null;
  preselectedDoc?: ApplicantResumeDocumentMeta | null;
  onImprove?: (ctx: ImproveContext) => void;
}) {
  const { uploads_enabled, malware_scanning } = usePublicConfig();
  const [resumes, setResumes] = useState<LibraryResume[]>([]);
  const [docs, setDocs] = useState<ApplicantResumeDocumentMeta[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [selectedDocId, setSelectedDocId] = useState<number | null>(null);
  const [jd, setJd] = useState('');
  const [loading, setLoading] = useState(false);
  const [stage, setStage] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ApplicantAnalysis | null>(null);
  const [history, setHistory] = useState<ApplicantAnalysis[]>([]);
  const [uploading, setUploading] = useState(false);
  const [preview, setPreview] = useState<{ id: number; url: string; name: string } | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const handledPreselect = useRef<number>(-1);

  const refreshAll = useCallback(() => {
    libraryApi.list().then(setResumes).catch(() => {});
    applicantResumeApi.list().then(setDocs).catch(() => {});
    analysesApi.list().then(setHistory).catch(() => {});
  }, []);
  useEffect(() => { refreshAll(); }, [refreshAll]);

  useEffect(() => {
    if (preselected && preselected.id !== handledPreselect.current) {
      handledPreselect.current = preselected.id;
      setSelectedId(preselected.id);
      setSelectedDocId(null);
    }
  }, [preselected]);

  const handledDocPreselect = useRef<number>(-1);
  useEffect(() => {
    if (preselectedDoc && preselectedDoc.id !== handledDocPreselect.current) {
      handledDocPreselect.current = preselectedDoc.id;
      setSelectedDocId(preselectedDoc.id);
      setSelectedId(null);
    }
  }, [preselectedDoc]);

  useEffect(() => {
    if (!loading) { setStage(0); return; }
    const t = setInterval(() => setStage((s) => (s + 1) % STAGES.length), 1800);
    return () => clearInterval(t);
  }, [loading]);

  const selected = resumes.find((r) => r.id === selectedId) ?? null;
  const selectedDoc = docs.find((d) => d.id === selectedDocId) ?? null;
  const jdLen = jd.trim().length;
  const hasSource = (selectedId != null) !== (selectedDocId != null);
  const canSubmit = hasSource && !loading && !uploading && jdLen >= 50;

  const friendlyError = (e: unknown): string => {
    const ax = e as { response?: { status?: number; data?: { detail?: unknown; message?: unknown } }; code?: string };
    if (ax?.code === 'ECONNABORTED' || ax?.code === 'ETIMEDOUT') return 'Request timed out — please try again.';
    if (ax?.response?.status === 429) return 'Too many requests — please wait a moment and try again.';
    const d = ax?.response?.data?.detail ?? ax?.response?.data?.message;
    return typeof d === 'string' ? d : 'Analysis failed — please try again.';
  };

  const submit = async () => {
    if (!canSubmit) return;
    setLoading(true);
    setError(null);
    try {
      const res = await analysesApi.create(selectedId, selectedDocId, jd);
      setResult(res);
      refreshAll();
    } catch (e) {
      setError(friendlyError(e));
    } finally {
      setLoading(false);
    }
  };

  const loadResult = async (id: number) => {
    setError(null);
    try {
      const full = await analysesApi.get(id);
      setResult(full);
      if (full.resume_id) { setSelectedId(full.resume_id); setSelectedDocId(null); }
      else if (full.document_id) { setSelectedDocId(full.document_id); setSelectedId(null); }
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (e) {
      setError(friendlyError(e));
    }
  };

  const removeResult = async (id: number) => {
    try {
      await analysesApi.remove(id);
      if (result?.id === id) setResult(null);
      refreshAll();
    } catch { setError('Delete failed — try again.'); }
  };

  const uploadNew = async (f: File) => {
    setUploading(true);
    setError(null);
    try {
      const r = await libraryApi.upload(f);
      await libraryApi.list().then(setResumes);
      setSelectedId(r.id);
      setNoticeUpload(r.filename);
    } catch (e) {
      const ax = e as { response?: { data?: { detail?: unknown; message?: unknown } } };
      const d = ax?.response?.data?.detail ?? ax?.response?.data?.message;
      setError(typeof d === 'string' ? d : 'Upload failed.');
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = '';
    }
  };
  const [uploadNotice, setNoticeUpload] = useState<string | null>(null);

  const previewResume = async (r: LibraryResume) => {
    try {
      const blob = await libraryApi.downloadBlob(r.id);
      const url = URL.createObjectURL(blob);
      setPreview((p) => { if (p) URL.revokeObjectURL(p.url); return { id: r.id, url, name: r.filename }; });
    } catch { setError('Preview failed.'); }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight">Resume Analysis</h1>
        <p className="text-sm text-slate-400 mt-1">
          Select a resume from your library, paste a job description, and get an explainable match analysis.
        </p>
      </div>

      <div className="glass-panel p-6 sm:p-8 space-y-5">
        <ScannerStatusNote malware_scanning={malware_scanning} />

        {/* Resume selection */}
        <div>
          <p className="text-xs font-semibold text-slate-400 mb-2">1 · Choose a resume</p>
          {resumes.length === 0 ? (
            <p className="text-xs text-amber-300/90 bg-amber-500/10 border border-amber-500/20 rounded-xl px-4 py-3">
              Your library is empty — upload a resume first (My Resumes), then come back to analyse it.
            </p>
          ) : (
            <div className="space-y-2">
              <div className="relative">
                <select
                  value={selectedId ?? ''}
                  onChange={(e) => { setSelectedId(e.target.value ? Number(e.target.value) : null); setSelectedDocId(null); }}
                  className="w-full appearance-none rounded-xl bg-white/5 border border-white/10 px-3 py-2.5 pr-9 text-sm text-slate-200 focus:outline-none focus:border-cyan-500/50"
                >
                  <option value="">Select a resume…</option>
                  {resumes.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.filename}{r.is_default ? ' (default)' : ''}
                    </option>
                  ))}
                </select>
                <ChevronDown className="w-4 h-4 text-muted absolute right-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              </div>
              {selected && (
                <div className="flex items-center gap-3 rounded-xl bg-white/5 border border-white/10 px-3 py-2.5">
                  <FileUp className="w-4 h-4 text-cyan-400 shrink-0" />
                  <p className="text-xs text-slate-300 truncate flex-1">
                    Selected: <span className="font-bold text-white">{selected.filename}</span>
                  </p>
                  <button onClick={() => previewResume(selected)}
                          className="text-[11px] font-semibold text-cyan-400 hover:text-cyan-300 flex items-center gap-1">
                    <Eye className="w-3 h-3" /> Preview
                  </button>
                </div>
              )}
              {uploads_enabled && (
                <label className="flex items-center gap-2 text-[11px] text-muted cursor-pointer">
                  <FilePlus2 className="w-3.5 h-3.5" />
                  Or upload a new resume:
                  <input ref={fileRef} type="file" accept=".pdf,.docx" className="hidden"
                         disabled={uploading}
                         onChange={(e) => { const f = e.target.files?.[0]; if (f) uploadNew(f); }} />
                  <span className="text-cyan-400 font-semibold hover:text-cyan-300">
                    {uploading ? 'Uploading…' : 'Choose file'}
                  </span>
                </label>
              )}
              {uploadNotice && <p className="text-[11px] text-emerald-400">Added "{uploadNotice}" and selected it.</p>}
            </div>
          )}

          {/* Or an earlier generated version */}
          {docs.length > 0 && (
            <div className="mt-3 pt-3 border-t border-white/5">
              <p className="text-[10px] font-semibold text-muted mb-1.5">…or analyse an earlier generated version</p>
              <div className="relative">
                <select
                  value={selectedDocId ?? ''}
                  onChange={(e) => { setSelectedDocId(e.target.value ? Number(e.target.value) : null); setSelectedId(null); }}
                  className="w-full appearance-none rounded-xl bg-white/5 border border-white/10 px-3 py-2 pr-9 text-sm text-slate-200 focus:outline-none focus:border-violet-500/50"
                >
                  <option value="">Select a generated version…</option>
                  {docs.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.filename} — {d.kind}{d.created_at ? ` · ${new Date(d.created_at).toLocaleDateString()}` : ''}
                    </option>
                  ))}
                </select>
                <ChevronDown className="w-4 h-4 text-muted absolute right-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              </div>
              {selectedDoc && (
                <p className="mt-2 text-xs text-slate-300">
                  Selected version: <span className="font-bold text-white">{selectedDoc.filename}</span>
                  <span className="text-muted"> ({selectedDoc.kind})</span>
                </p>
              )}
            </div>
          )}
        </div>

        {/* JD input */}
        <div>
          <p className="text-xs font-semibold text-slate-400 mb-2">2 · Paste the job description</p>
          <textarea
            value={jd} onChange={(e) => setJd(e.target.value)} rows={7}
            placeholder="Paste the full job posting here (min 50 characters)…"
            className="w-full rounded-xl bg-white/5 border border-white/10 px-3 py-2 text-sm text-slate-200 placeholder:text-muted focus:outline-none focus:border-cyan-500/50 resize-y"
          />
          <div className="mt-1 flex justify-between text-[10px] text-muted">
            <span>{jdLen > 0 && jdLen < 50 ? `${50 - jdLen} more characters needed` : ''}</span>
            <span className="tabular-nums">{jdLen.toLocaleString()} chars</span>
          </div>
        </div>

        <button
          onClick={submit} disabled={!canSubmit}
          className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-violet-500 text-sm font-bold text-white hover:opacity-90 transition-opacity disabled:opacity-40 disabled:cursor-not-allowed"
        >
          {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileUp className="w-4 h-4" />}
          {loading ? 'Analyzing…' : result ? 'Run New Analysis' : 'Analyse Resume'}
        </button>
        {loading && <p className="text-xs text-muted" role="status">{STAGES[stage]}</p>}
        {error && (
          <p className="text-xs text-rose-400 flex items-center gap-1.5" role="alert">
            <AlertTriangle className="w-3.5 h-3.5" /> {error}
          </p>
        )}
      </div>

      {/* Result */}
      {result && (
        <div className="glass-panel p-6 space-y-4">
          <div className="flex items-center justify-between">
            <p className="text-sm font-bold text-white">
              Analysis result{result.filename ? ` — ${result.filename}` : ''}
            </p>
            <p className="text-[10px] text-muted">
              {result.scoring_version ?? ''}{result.created_at ? ` · ${new Date(result.created_at).toLocaleString()}` : ''}
            </p>
          </div>
          {result.job_description && (
            <details className="text-xs">
              <summary className="text-muted cursor-pointer font-semibold">Job description used</summary>
              <p className="mt-1 text-slate-400 whitespace-pre-wrap bg-white/5 rounded-lg p-3 max-h-40 overflow-y-auto">{result.job_description}</p>
            </details>
          )}
          <AnalysisResult
            item={result}
            onImprove={onImprove ? () => onImprove({
              resume: resumes.find((r) => r.id === result.resume_id) ?? null,
              documentId: result.document_id,
              analysis: (result.analysis ?? {}) as Record<string, unknown>,
              analysisId: result.id,
              nonce: Date.now(),
            }) : undefined}
          />
        </div>
      )}

      {/* History */}
      {history.length > 0 && (
        <div className="space-y-2">
          <p className="text-xs font-bold text-slate-400">Analysis history ({history.length})</p>
          <ul className="space-y-1.5">
            {history.map((h) => (
              <li key={h.id} className="flex items-center gap-3 rounded-lg bg-white/5 border border-white/10 px-3 py-2">
                <button onClick={() => loadResult(h.id)} className="flex-1 text-left min-w-0">
                  <p className="text-xs text-slate-300 truncate">{h.filename ?? 'Document version'}</p>
                  <p className="text-[10px] text-muted">
                    {h.created_at ? new Date(h.created_at).toLocaleString() : ''}
                    {h.verdict ? ` · ${h.verdict}` : ''}
                  </p>
                </button>
                <span className={`text-sm font-black ${scoreColor(h.score)}`}>{Math.round(h.score)}%</span>
                <button onClick={() => removeResult(h.id)} aria-label="Delete analysis"
                        className="p-1.5 rounded-lg text-muted hover:text-rose-400 hover:bg-rose-500/10">
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {preview && (
        <div className="fixed inset-0 z-[60] bg-black/70 backdrop-blur-sm flex items-center justify-center p-4"
             onClick={() => { URL.revokeObjectURL(preview.url); setPreview(null); }}>
          <div className="bg-[#0b1220] border border-white/10 rounded-2xl max-w-3xl w-full max-h-[85vh] flex flex-col"
               onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between px-4 py-3 border-b border-white/10">
              <p className="text-sm font-bold text-white truncate">{preview.name}</p>
              <button onClick={() => { URL.revokeObjectURL(preview.url); setPreview(null); }}
                      className="text-xs font-bold text-slate-400 hover:text-white">Close</button>
            </div>
            <iframe title="Resume preview" src={preview.url} className="flex-1 w-full bg-white rounded-b-2xl min-h-[60vh]" />
          </div>
        </div>
      )}
    </div>
  );
}
