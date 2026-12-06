import { useEffect, useState } from 'react';
import { Loader2, Save, AlertTriangle, CheckCircle2, FileUp } from 'lucide-react';
import { libraryApi, profileApi, type LibraryResume, type ProfileSections } from '../lib/api';

const SECTION_FIELDS: { key: string; label: string; hint: string }[] = [
  { key: 'personal', label: 'Personal information', hint: 'name, headline, location…' },
  { key: 'contact', label: 'Contact information', hint: 'email, phone…' },
  { key: 'links', label: 'Links', hint: 'LinkedIn, GitHub, portfolio…' },
  { key: 'education', label: 'Education', hint: 'degrees, institutions, years' },
  { key: 'experience', label: 'Experience', hint: 'roles, companies, achievements' },
  { key: 'internships', label: 'Internships', hint: 'internship roles' },
  { key: 'skills', label: 'Skills', hint: 'technical and soft skills' },
  { key: 'projects', label: 'Projects', hint: 'notable projects' },
  { key: 'certifications', label: 'Certifications', hint: 'licenses, certificates' },
  { key: 'achievements', label: 'Achievements', hint: 'awards, publications' },
  { key: 'languages', label: 'Languages', hint: 'spoken languages' },
  { key: 'preferences', label: 'Resume preferences', hint: 'template, tone, length' },
];

function SectionEditor({ section, value, onChange }: {
  section: string; value: unknown; onChange: (v: unknown) => void;
}) {
  const [text, setText] = useState('');
  const [mode, setMode] = useState<'json' | 'simple'>('json');
  const [dirty, setDirty] = useState(false);

  // Simple mode for flat key/value sections
  const isFlat = value != null && typeof value === 'object' && !Array.isArray(value)
    && Object.values(value as Record<string, unknown>).every((v) => typeof v === 'string' || typeof v === 'number');

  useEffect(() => {
    setText(JSON.stringify(value ?? {}, null, 2));
    setMode(isFlat ? 'simple' : 'json');
    setDirty(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [section]);

  const commit = (raw: string) => {
    try {
      onChange(JSON.parse(raw));
      setDirty(false);
    } catch {
      setDirty(true); // invalid JSON — keep local text, don't propagate
    }
  };

  if (mode === 'simple' && isFlat) {
    const obj = (value ?? {}) as Record<string, unknown>;
    return (
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        {Object.entries(obj).map(([k, v]) => (
          <label key={k} className="block">
            <span className="text-[10px] font-bold text-muted uppercase tracking-wider">{k.replace(/_/g, ' ')}</span>
            <input
              className="mt-1 w-full rounded-lg bg-white/5 border border-white/10 px-2.5 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-cyan-500/50"
              value={String(v ?? '')}
              onChange={(e) => onChange({ ...obj, [k]: e.target.value })}
            />
          </label>
        ))}
        <button type="button" onClick={() => setMode('json')}
                className="text-[10px] font-semibold text-cyan-400 hover:text-cyan-300 sm:col-span-2">
          Advanced (JSON)
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-1.5">
      <textarea
        value={text}
        onChange={(e) => { setText(e.target.value); commit(e.target.value); }}
        rows={6}
        spellCheck={false}
        className={`w-full rounded-xl bg-white/5 border px-3 py-2 text-xs font-mono text-slate-200 focus:outline-none resize-y ${
          dirty ? 'border-rose-500/50' : 'border-white/10 focus:border-cyan-500/50'}`}
        placeholder='{"key": "value"} or a JSON array'
      />
      {dirty && <p className="text-[10px] text-rose-400">Invalid JSON — fix before saving.</p>}
      {isFlat && (
        <button type="button" onClick={() => setMode('simple')}
                className="text-[10px] font-semibold text-cyan-400 hover:text-cyan-300">
          Simple form
        </button>
      )}
    </div>
  );
}

export default function Profile() {
  const [sections, setSections] = useState<ProfileSections>({});
  const [pct, setPct] = useState(0);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resumes, setResumes] = useState<LibraryResume[]>([]);
  const [importId, setImportId] = useState('');
  const [importing, setImporting] = useState(false);
  const [importNotice, setImportNotice] = useState<string | null>(null);

  useEffect(() => {
    profileApi.get()
      .then((p) => { setSections(p.sections); setPct(p.completion_pct); })
      .catch(() => setError('Could not load profile.'))
      .finally(() => setLoading(false));
    libraryApi.list().then(setResumes).catch(() => {});
  }, []);

  const save = async () => {
    setSaving(true);
    setError(null);
    setSaved(false);
    try {
      const p = await profileApi.update(sections);
      setPct(p.completion_pct);
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    } catch {
      setError('Save failed — please try again.');
    } finally {
      setSaving(false);
    }
  };

  const setSection = (key: string, v: unknown) =>
    setSections((s) => ({ ...s, [key]: v }));

  const isEmptySection = (v: unknown): boolean =>
    v == null
    || (typeof v === 'object' && !Array.isArray(v) && Object.keys(v as object).length === 0)
    || (Array.isArray(v) && v.length === 0);

  // Pre-fill empty sections from a library resume's parsed content.
  // Existing profile data always wins — nothing is overwritten.
  const doImport = async () => {
    const id = Number(importId);
    if (!id || importing) return;
    setImporting(true);
    setError(null);
    setImportNotice(null);
    try {
      const res = await profileApi.importResume(id);
      let filled = 0;
      setSections((prev) => {
        const next = { ...prev };
        for (const [k, v] of Object.entries(res.sections)) {
          if (isEmptySection(next[k])) { next[k] = v; filled += 1; }
        }
        return next;
      });
      setImportNotice(
        filled > 0
          ? `Imported ${filled} section${filled === 1 ? '' : 's'} from "${res.filename}" — review below and save.`
          : `"${res.filename}" had no new sections to import — your existing profile was kept.`,
      );
    } catch {
      setError('Import failed — the resume may not have parsed content.');
    } finally {
      setImporting(false);
    }
  };

  if (loading) {
    return <div className="flex justify-center py-24"><Loader2 className="w-6 h-6 animate-spin text-cyan-400" /></div>;
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">Career Profile</h1>
          <p className="text-sm text-slate-400 mt-1">
            Optional supporting information used to tailor resume improvements. Fill in what you want — nothing is required.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <div className="text-right">
            <p className="text-lg font-black text-white">{Math.round(pct)}%</p>
            <p className="text-[10px] text-muted">complete</p>
          </div>
          <button onClick={save} disabled={saving}
                  className="flex items-center gap-2 px-4 py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-violet-500 text-xs font-bold text-white hover:opacity-90 disabled:opacity-50">
            {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
            Save profile
          </button>
        </div>
      </div>

      {resumes.length > 0 && (
        <div className="glass-panel p-4 flex flex-wrap items-center gap-3">
          <FileUp className="w-4 h-4 text-cyan-400 shrink-0" />
          <p className="text-xs text-slate-300 flex-1 min-w-[180px]">
            Import from a resume — fills only <span className="font-semibold">empty</span> sections; your existing data is kept.
          </p>
          <select value={importId} onChange={(e) => setImportId(e.target.value)}
                  className="rounded-lg bg-white/5 border border-white/10 px-2.5 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-cyan-500/50">
            <option value="">Choose resume…</option>
            {resumes.map((r) => (
              <option key={r.id} value={r.id}>{r.filename}</option>
            ))}
          </select>
          <button onClick={doImport} disabled={!importId || importing}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-cyan-500/15 border border-cyan-500/25 text-[11px] font-bold text-cyan-300 hover:bg-cyan-500/25 disabled:opacity-40">
            {importing ? <Loader2 className="w-3 h-3 animate-spin" /> : <FileUp className="w-3 h-3" />}
            Import
          </button>
        </div>
      )}
      {importNotice && <p className="text-xs text-emerald-400">{importNotice}</p>}

      {saved && <p className="text-xs text-emerald-400 flex items-center gap-1.5"><CheckCircle2 className="w-3.5 h-3.5" />Profile saved.</p>}
      {error && <p className="text-xs text-rose-400 flex items-center gap-1.5"><AlertTriangle className="w-3.5 h-3.5" />{error}</p>}

      <div className="space-y-4">
        {SECTION_FIELDS.map(({ key, label, hint }) => (
          <details key={key} open={key === 'personal' || key === 'contact'}
                   className="glass-panel p-5 group">
            <summary className="cursor-pointer text-sm font-bold text-white flex items-center justify-between">
              {label}
              <span className="text-[10px] font-normal text-muted">{hint}</span>
            </summary>
            <div className="mt-4">
              <SectionEditor section={key} value={sections[key]} onChange={(v) => setSection(key, v)} />
            </div>
          </details>
        ))}
      </div>
    </div>
  );
}
