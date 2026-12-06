import { useCallback, useEffect, useState } from 'react';
import { FileText, Loader2, Trash2, Eye, Download, Pencil, BarChart3 } from 'lucide-react';
import { applicantResumeApi, type ApplicantResumeDocumentMeta } from '../lib/api';

const KIND_LABELS: Record<string, string> = {
  manual: 'Manual edit',
  ai_improved: 'AI-improved',
  export: 'Export',
};

export default function Documents({ onEdit, onAnalyze }: {
  onEdit: (doc: ApplicantResumeDocumentMeta) => void;
  onAnalyze?: (doc: ApplicantResumeDocumentMeta) => void;
}) {
  const [docs, setDocs] = useState<ApplicantResumeDocumentMeta[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<{ id: number; url: string; name: string } | null>(null);

  const refresh = useCallback(() => {
    applicantResumeApi.list().then(setDocs).catch(() => setError('Could not load documents.'))
      .finally(() => setLoading(false));
  }, []);
  useEffect(() => { refresh(); }, [refresh]);

  const blobFor = async (id: number) => applicantResumeApi.downloadBlob(id);

  const doPreview = async (d: ApplicantResumeDocumentMeta) => {
    try {
      const blob = await blobFor(d.id);
      const url = URL.createObjectURL(blob);
      setPreview((p) => { if (p) URL.revokeObjectURL(p.url); return { id: d.id, url, name: d.filename }; });
    } catch { setError('Preview failed.'); }
  };

  const doDownload = async (d: ApplicantResumeDocumentMeta) => {
    try {
      const blob = await blobFor(d.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url; a.download = d.filename; a.click();
      URL.revokeObjectURL(url);
    } catch { setError('Download failed.'); }
  };

  const doDelete = async (d: ApplicantResumeDocumentMeta) => {
    if (!window.confirm(`Delete "${d.filename}"?`)) return;
    try {
      await applicantResumeApi.remove(d.id);
      if (preview?.id === d.id) { URL.revokeObjectURL(preview.url); setPreview(null); }
      refresh();
    } catch { setError('Delete failed.'); }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight">Generated Versions</h1>
        <p className="text-sm text-slate-400 mt-1">
          Resume documents you've edited and exported. Originals in My Resumes are never modified.
        </p>
      </div>

      {loading ? (
        <div className="flex justify-center py-12"><Loader2 className="w-6 h-6 animate-spin text-cyan-400" /></div>
      ) : docs.length === 0 ? (
        <div className="glass-panel p-10 text-center space-y-2">
          <FileText className="w-8 h-8 text-muted mx-auto" />
          <p className="text-sm text-slate-300 font-semibold">No generated versions yet</p>
          <p className="text-xs text-muted">
            Edit a resume in the Resume Builder or improve one from an analysis — exports appear here.
          </p>
        </div>
      ) : (
        <ul className="space-y-2.5">
          {docs.map((d) => (
            <li key={d.id} className="glass-panel p-4 flex flex-wrap items-center gap-3">
              <div className="w-9 h-9 rounded-lg bg-cyan-500/10 border border-cyan-500/20 flex items-center justify-center shrink-0">
                <FileText className="w-4 h-4 text-cyan-300" />
              </div>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-bold text-white truncate">{d.filename}</p>
                <p className="text-[10px] text-muted">
                  {KIND_LABELS[d.kind] ?? d.kind} · {d.template} template
                  {d.created_at ? ` · ${new Date(d.created_at).toLocaleDateString()}` : ''}
                </p>
              </div>
              <div className="flex items-center gap-1">
                {onAnalyze && (
                  <button onClick={() => onAnalyze(d)} title="Analyse this version against a job description"
                          className="p-1.5 rounded-lg text-muted hover:text-cyan-300 hover:bg-cyan-500/10"><BarChart3 className="w-3.5 h-3.5" /></button>
                )}
                <button onClick={() => onEdit(d)} title="Open in editor"
                        className="p-1.5 rounded-lg text-muted hover:text-white hover:bg-white/10"><Pencil className="w-3.5 h-3.5" /></button>
                <button onClick={() => doPreview(d)} title="Preview PDF"
                        className="p-1.5 rounded-lg text-muted hover:text-white hover:bg-white/10"><Eye className="w-3.5 h-3.5" /></button>
                <button onClick={() => doDownload(d)} title="Download PDF"
                        className="p-1.5 rounded-lg text-muted hover:text-white hover:bg-white/10"><Download className="w-3.5 h-3.5" /></button>
                <button onClick={() => doDelete(d)} title="Delete"
                        className="p-1.5 rounded-lg text-muted hover:text-rose-400 hover:bg-rose-500/10"><Trash2 className="w-3.5 h-3.5" /></button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {error && <p className="text-xs text-rose-400">{error}</p>}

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
            <iframe title="PDF preview" src={preview.url} className="flex-1 w-full bg-white rounded-b-2xl min-h-[60vh]" />
          </div>
        </div>
      )}
    </div>
  );
}
