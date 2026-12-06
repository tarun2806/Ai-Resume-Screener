import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Loader2, Trash2, Pencil, Star, Download, Eye, FileText,
  AlertTriangle, CheckCircle2, Wand2, BarChart3,
} from 'lucide-react';
import { libraryApi, type LibraryResume } from '../lib/api';
import { usePublicConfig } from '../hooks/usePublicConfig';
import { ScannerStatusNote } from '../components/ScannerStatusNote';

function fmtSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

export default function Resumes({ onAnalyze, onEdit }: {
  onAnalyze: (resume: LibraryResume) => void;
  onEdit: (resume: LibraryResume) => void;
}) {
  const { uploads_enabled, malware_scanning } = usePublicConfig();
  const fileRef = useRef<HTMLInputElement>(null);
  const [resumes, setResumes] = useState<LibraryResume[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [renaming, setRenaming] = useState<number | null>(null);
  const [renameVal, setRenameVal] = useState('');
  const [preview, setPreview] = useState<{ id: number; url: string; name: string } | null>(null);

  const refresh = useCallback(() => {
    libraryApi.list().then(setResumes).catch(() => setError('Could not load resumes.'))
      .finally(() => setLoading(false));
  }, []);
  useEffect(() => { refresh(); }, [refresh]);

  const upload = async (f: File) => {
    if (uploading) return;
    setUploading(true);
    setError(null);
    setNotice(null);
    try {
      const r = await libraryApi.upload(f);
      setNotice(`"${r.filename}" added to your library.`);
      refresh();
    } catch (e) {
      const ax = e as { response?: { data?: { detail?: unknown; message?: unknown } } };
      const d = ax?.response?.data?.detail ?? ax?.response?.data?.message;
      setError(typeof d === 'string' ? d : 'Upload failed — please try again.');
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = '';
    }
  };

  const doRename = async (id: number) => {
    const name = renameVal.trim();
    if (!name) { setRenaming(null); return; }
    try {
      await libraryApi.rename(id, name);
      setRenaming(null);
      refresh();
    } catch {
      setError('Rename failed.');
    }
  };

  const doDelete = async (r: LibraryResume) => {
    if (!window.confirm(`Delete "${r.filename}"? Past analyses keep their results.`)) return;
    try {
      await libraryApi.remove(r.id);
      if (preview?.id === r.id) { URL.revokeObjectURL(preview.url); setPreview(null); }
      refresh();
    } catch {
      setError('Delete failed.');
    }
  };

  const doDefault = async (r: LibraryResume) => {
    try { await libraryApi.setDefault(r.id); refresh(); }
    catch { setError('Could not set default.'); }
  };

  const doDownload = async (r: LibraryResume) => {
    try {
      const blob = await libraryApi.downloadBlob(r.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url; a.download = r.filename; a.click();
      URL.revokeObjectURL(url);
    } catch { setError('Download failed.'); }
  };

  const doPreview = async (r: LibraryResume) => {
    try {
      const blob = await libraryApi.downloadBlob(r.id);
      const url = URL.createObjectURL(blob);
      setPreview((p) => { if (p) URL.revokeObjectURL(p.url); return { id: r.id, url, name: r.filename }; });
    } catch { setError('Preview failed.'); }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight">My Resumes</h1>
        <p className="text-sm text-slate-400 mt-1">
          Your private resume library. Originals are stored securely and never modified.
        </p>
      </div>

      <div className="glass-panel p-5 space-y-3">
        <ScannerStatusNote malware_scanning={malware_scanning} />
        {!uploads_enabled ? (
          <p className="text-sm text-amber-300/90">Uploads are temporarily unavailable.</p>
        ) : (
          <label className="block">
            <span className="text-xs font-semibold text-slate-400">Upload a resume (PDF or DOCX, max 5 MB)</span>
            <input
              ref={fileRef} type="file" accept=".pdf,.docx"
              disabled={uploading}
              onChange={(e) => { const f = e.target.files?.[0]; if (f) upload(f); }}
              className="mt-1 block w-full text-sm text-slate-300 file:mr-3 file:rounded-lg file:border-0 file:bg-cyan-500/15 file:px-3 file:py-2 file:text-xs file:font-semibold file:text-cyan-300 hover:file:bg-cyan-500/25"
            />
          </label>
        )}
        {uploading && (
          <p className="text-xs text-muted flex items-center gap-2" role="status">
            <Loader2 className="w-3.5 h-3.5 animate-spin" /> Scanning and parsing…
          </p>
        )}
        {error && <p className="text-xs text-rose-400 flex items-center gap-1.5" role="alert"><AlertTriangle className="w-3.5 h-3.5" />{error}</p>}
        {notice && <p className="text-xs text-emerald-400 flex items-center gap-1.5"><CheckCircle2 className="w-3.5 h-3.5" />{notice}</p>}
      </div>

      {loading ? (
        <div className="flex justify-center py-12"><Loader2 className="w-6 h-6 animate-spin text-cyan-400" /></div>
      ) : resumes.length === 0 ? (
        <div className="glass-panel p-10 text-center space-y-2">
          <FileText className="w-8 h-8 text-muted mx-auto" />
          <p className="text-sm text-slate-300 font-semibold">No resumes yet</p>
          <p className="text-xs text-muted">Upload your first resume above to start analysing it against job descriptions.</p>
        </div>
      ) : (
        <ul className="space-y-2.5">
          {resumes.map((r) => (
            <li key={r.id} className="glass-panel p-4 flex flex-wrap items-center gap-3">
              <div className="w-9 h-9 rounded-lg bg-violet-500/10 border border-violet-500/20 flex items-center justify-center shrink-0">
                <FileText className="w-4 h-4 text-violet-300" />
              </div>
              <div className="min-w-0 flex-1">
                {renaming === r.id ? (
                  <input
                    autoFocus value={renameVal}
                    onChange={(e) => setRenameVal(e.target.value)}
                    onBlur={() => doRename(r.id)}
                    onKeyDown={(e) => { if (e.key === 'Enter') doRename(r.id); if (e.key === 'Escape') setRenaming(null); }}
                    className="w-full max-w-xs rounded-lg bg-white/5 border border-cyan-500/40 px-2 py-1 text-sm text-slate-200 focus:outline-none"
                  />
                ) : (
                  <p className="text-sm font-bold text-white truncate flex items-center gap-2">
                    {r.filename}
                    {r.is_default && <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-amber-500/15 border border-amber-500/25 text-amber-300">DEFAULT</span>}
                  </p>
                )}
                <p className="text-[10px] text-muted">
                  {fmtSize(r.size_bytes)} · {r.content_type || 'document'} · uploaded {r.created_at ? new Date(r.created_at).toLocaleDateString() : ''}
                  {r.has_parsed_document ? ' · parsed' : ''}
                </p>
              </div>
              <div className="flex items-center gap-1 flex-wrap">
                <button onClick={() => onAnalyze(r)} title="Analyse against a job description"
                        className="flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-cyan-500/15 border border-cyan-500/25 text-[11px] font-bold text-cyan-300 hover:bg-cyan-500/25">
                  <BarChart3 className="w-3 h-3" /> Analyse
                </button>
                {r.has_parsed_document && (
                  <button onClick={() => onEdit(r)} title="Edit in resume builder"
                          className="flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-violet-500/15 border border-violet-500/25 text-[11px] font-bold text-violet-300 hover:bg-violet-500/25">
                    <Wand2 className="w-3 h-3" /> Edit
                  </button>
                )}
                <button onClick={() => doPreview(r)} title="Preview"
                        className="p-1.5 rounded-lg text-muted hover:text-white hover:bg-white/10"><Eye className="w-3.5 h-3.5" /></button>
                <button onClick={() => doDownload(r)} title="Download original"
                        className="p-1.5 rounded-lg text-muted hover:text-white hover:bg-white/10"><Download className="w-3.5 h-3.5" /></button>
                <button onClick={() => { setRenaming(r.id); setRenameVal(r.filename); }} title="Rename"
                        className="p-1.5 rounded-lg text-muted hover:text-white hover:bg-white/10"><Pencil className="w-3.5 h-3.5" /></button>
                {!r.is_default && (
                  <button onClick={() => doDefault(r)} title="Set as default"
                          className="p-1.5 rounded-lg text-muted hover:text-amber-300 hover:bg-amber-500/10"><Star className="w-3.5 h-3.5" /></button>
                )}
                <button onClick={() => doDelete(r)} title="Delete"
                        className="p-1.5 rounded-lg text-muted hover:text-rose-400 hover:bg-rose-500/10"><Trash2 className="w-3.5 h-3.5" /></button>
              </div>
            </li>
          ))}
        </ul>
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
            <iframe title={`Preview of ${preview.name}`} src={preview.url}
                    className="flex-1 w-full bg-white rounded-b-2xl min-h-[60vh]" />
          </div>
        </div>
      )}
    </div>
  );
}
