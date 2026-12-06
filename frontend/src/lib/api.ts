import axios from 'axios';

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1';

export const api = axios.create({ baseURL: API_BASE });

// ---------- auth token ----------
// JWT kept in localStorage; the server stores only its hash-equivalent
// state via user lookup — logout simply discards it client-side.
const TOKEN_KEY = 'aiscreenx_token';

export const tokenStore = {
  get: (): string | null => {
    try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
  },
  set: (t: string) => { try { localStorage.setItem(TOKEN_KEY, t); } catch { /* private mode */ } },
  clear: () => { try { localStorage.removeItem(TOKEN_KEY); } catch { /* noop */ } },
};

api.interceptors.request.use((config) => {
  const t = tokenStore.get();
  if (t) config.headers.Authorization = `Bearer ${t}`;
  return config;
});

api.interceptors.response.use(
  (res) => res,
  (err) => {
    // Expired/invalid token -> force re-login.
    if (err.response?.status === 401) {
      const url = err.config?.url ?? '';
      if (tokenStore.get() && !url.includes('/auth/')) {
        tokenStore.clear();
        window.dispatchEvent(new Event('aiscreenx:unauthorized'));
      }
    }
    return Promise.reject(err);
  }
);

// ---------- runtime config ----------
export interface PublicConfig {
  uploads_enabled: boolean;
  demo_mode: boolean;
  malware_scanning?: 'disabled' | 'optional' | 'required' | 'unavailable_required';
}
export const getPublicConfig = () =>
  api.get<PublicConfig>('/config').then((r) => r.data);

// ---------- auth ----------
export interface AuthUser { id: number; email: string; name: string; role: string; email_verified?: boolean }
export interface AuthResponse { token: string; user: AuthUser }
export interface AuthTokenResponse { ok: boolean; verified?: boolean; dev_token?: string }

export const authApi = {
  register: async (email: string, password: string, name: string): Promise<AuthResponse> => {
    const { data } = await api.post<AuthResponse>('/auth/register', { email, password, name });
    tokenStore.set(data.token);
    return data;
  },
  login: async (email: string, password: string): Promise<AuthResponse> => {
    const { data } = await api.post<AuthResponse>('/auth/login', { email, password });
    tokenStore.set(data.token);
    return data;
  },
  me: async (): Promise<AuthUser> => {
    const { data } = await api.get<{ user: AuthUser }>('/auth/me');
    return data.user;
  },
  logout: () => tokenStore.clear(),
  forgotPassword: async (email: string): Promise<AuthTokenResponse> =>
    (await api.post<AuthTokenResponse>('/auth/forgot-password', { email })).data,
  resetPassword: async (token: string, password: string): Promise<{ ok: boolean }> =>
    (await api.post<{ ok: boolean }>('/auth/reset-password', { token, password })).data,
  sendVerification: async (): Promise<AuthTokenResponse> =>
    (await api.post<AuthTokenResponse>('/auth/verify-email/send')).data,
  confirmVerification: async (token: string): Promise<{ verified: boolean }> =>
    (await api.post<{ verified: boolean }>('/auth/verify-email/confirm', { token })).data,
};

// ---------- career profile ----------
export type ProfileSections = Record<string, unknown>;
export interface ProfileResponse {
  sections: ProfileSections;
  completion_pct: number;
  updated_at?: string | null;
}
export const profileApi = {
  get: async (): Promise<ProfileResponse> =>
    (await api.get<ProfileResponse>('/profile')).data,
  update: async (sections: ProfileSections): Promise<ProfileResponse> =>
    (await api.put<ProfileResponse>('/profile', { sections })).data,
  importResume: async (resumeId: number): Promise<{
    resume_id: number; filename: string; sections: ProfileSections;
  }> =>
    (await api.post('/profile/import-resume', { resume_id: resumeId })).data,
};

// ---------- resume library ----------
export interface LibraryResume {
  id: number;
  filename: string;
  size_bytes: number;
  content_type: string;
  is_default: boolean;
  has_parsed_document: boolean;
  document?: ResumeDocument | null;
  created_at?: string | null;
  updated_at?: string | null;
}
export const libraryApi = {
  list: async (): Promise<LibraryResume[]> =>
    (await api.get<{ resumes: LibraryResume[] }>('/applicant/resumes')).data.resumes,
  get: async (id: number): Promise<LibraryResume> =>
    (await api.get<LibraryResume>(`/applicant/resumes/${id}`)).data,
  upload: async (file: File): Promise<LibraryResume> => {
    const fd = new FormData();
    fd.append('file', file);
    const { data } = await api.post<LibraryResume>('/applicant/resumes', fd, { timeout: 90000 });
    return data;
  },
  rename: async (id: number, filename: string): Promise<LibraryResume> =>
    (await api.patch<LibraryResume>(`/applicant/resumes/${id}`, { filename })).data,
  setDefault: async (id: number): Promise<LibraryResume> =>
    (await api.patch<LibraryResume>(`/applicant/resumes/${id}`, { is_default: true })).data,
  remove: async (id: number): Promise<void> => {
    await api.delete(`/applicant/resumes/${id}`);
  },
  downloadBlob: async (id: number): Promise<Blob> =>
    (await api.get<Blob>(`/applicant/resumes/${id}/download`, { responseType: 'blob' })).data,
};

// ---------- analyses ----------
export interface ApplicantAnalysis {
  id: number;
  resume_id: number | null;
  document_id: number | null;
  filename?: string | null;
  score: number;
  verdict?: string;
  job_description?: string;
  analysis?: Record<string, unknown>;
  scoring_version?: string;
  created_at?: string | null;
}
export const analysesApi = {
  create: async (resumeId: number | null, documentId: number | null, jobDescription: string): Promise<ApplicantAnalysis> => {
    const fd = new FormData();
    if (resumeId != null) fd.append('resume_id', String(resumeId));
    if (documentId != null) fd.append('document_id', String(documentId));
    fd.append('job_description', jobDescription);
    const { data } = await api.post<ApplicantAnalysis>('/applicant/analyses', fd, { timeout: 90000 });
    return data;
  },
  list: async (): Promise<ApplicantAnalysis[]> =>
    (await api.get<{ analyses: ApplicantAnalysis[] }>('/applicant/analyses')).data.analyses,
  get: async (id: number): Promise<ApplicantAnalysis> =>
    (await api.get<ApplicantAnalysis>(`/applicant/analyses/${id}`)).data,
  remove: async (id: number): Promise<void> => {
    await api.delete(`/applicant/analyses/${id}`);
  },
};

// ---------- resume documents (editor output / PDF versions) ----------
export interface ResumeLink { label: string; url: string }
export interface ResumeExperienceEntry { title: string; subtitle: string; dates: string; bullets: string[] }
export interface ResumeProject { name: string; description: string; dates: string; bullets: string[]; link: string }
export interface ResumeEducation { degree: string | null; institution: string | null; year: string | null; raw: string }
export interface ResumeDocument {
  name: string | null;
  email: string | null;
  phone: string | null;
  location: string | null;
  links: ResumeLink[];
  summary: string;
  skills: string[];
  experience: ResumeExperienceEntry[];
  projects: ResumeProject[];
  education: ResumeEducation[];
  certifications: string[];
  section_order: string[];
  incomplete_sections: string[];
  extraction?: { experience_years?: number | null; sections_found?: string[] };
}
export interface ResumeSuggestion {
  id: string;
  kind: 'reorder_bullets' | 'draft_summary' | 'add_content_prompt' | 'quantify_prompt' | 'section_completion' | string;
  section: string;
  field_path?: string;
  entry_title?: string;
  skill?: string;
  original?: unknown;
  proposed?: unknown;
  rationale: string;
  category?: 'missing_information' | 'weak_presentation' | 'missing_evidence' | 'qualification_gap' | string;
  severity?: 'high' | 'medium' | 'low' | string;
}
export interface ApplicantResumeDocumentMeta {
  id: number;
  resume_id: number | null;
  source_analysis_id: number | null;
  kind: string;
  filename: string;
  template: string;
  document: ResumeDocument;
  has_pdf: boolean;
  created_at?: string | null;
}
export type DocumentKind = 'manual' | 'ai_improved' | 'export';

export const applicantResumeApi = {
  parse: async (file: File): Promise<ResumeDocument> => {
    const fd = new FormData();
    fd.append('file', file);
    const { data } = await api.post<{ document: ResumeDocument }>('/applicant/resume/parse', fd, { timeout: 90000 });
    return data.document;
  },
  suggestions: async (document: ResumeDocument, analysis?: Record<string, unknown> | null,
                    profile?: Record<string, unknown> | null): Promise<ResumeSuggestion[]> => {
    const { data } = await api.post<{ suggestions: ResumeSuggestion[] }>(
      '/applicant/resume/suggestions',
      { document, analysis: analysis ?? null, profile: profile ?? null });
    return data.suggestions;
  },
  previewHtml: async (document: ResumeDocument, template: string): Promise<string> => {
    const { data } = await api.post<{ html: string }>(
      '/applicant/resume/preview', { document, template });
    return data.html;
  },
  render: async (document: ResumeDocument, template: string, opts?: {
    resumeId?: number | null; sourceAnalysisId?: number | null; kind?: DocumentKind;
  }): Promise<ApplicantResumeDocumentMeta> => {
    const { data } = await api.post<ApplicantResumeDocumentMeta>('/applicant/documents', {
      document, template,
      resume_id: opts?.resumeId ?? null,
      source_analysis_id: opts?.sourceAnalysisId ?? null,
      kind: opts?.kind ?? 'manual',
    }, { timeout: 60000 });
    return data;
  },
  list: async (): Promise<ApplicantResumeDocumentMeta[]> =>
    (await api.get<{ documents: ApplicantResumeDocumentMeta[] }>('/applicant/documents')).data.documents,
  get: async (id: number): Promise<ApplicantResumeDocumentMeta> =>
    (await api.get<ApplicantResumeDocumentMeta>(`/applicant/documents/${id}`)).data,
  downloadBlob: async (id: number): Promise<Blob> =>
    (await api.get<Blob>(`/applicant/documents/${id}/download`, { responseType: 'blob' })).data,
  remove: async (id: number): Promise<void> => {
    await api.delete(`/applicant/documents/${id}`);
  },
};

export const accountApi = {
  delete: async (): Promise<void> => {
    await api.delete('/applicant/account');
  },
};
