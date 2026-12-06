import axios from 'axios';

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1';

export interface User {
  id: number;
  email: string;
  name: string;
  role: 'candidate' | 'recruiter' | 'admin';
  created_at?: string;
}

export interface AuthResponse {
  token: string;
  user: User;
}

const TOKEN_KEY = 'aiscreenx_token';

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

export const api = axios.create({ baseURL: API_BASE });

// Active organization context — sent as X-Org-Id; backend still verifies membership.
let activeOrgId: number | null = null;
export const orgContext = {
  get: () => activeOrgId,
  set: (id: number | null) => { activeOrgId = id; },
};

api.interceptors.request.use((config) => {
  const token = tokenStore.get();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  if (activeOrgId != null) config.headers['X-Org-Id'] = String(activeOrgId);
  return config;
});

api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response?.status === 401) {
      tokenStore.clear();
      if (err.config?.url?.includes('/public/')) anonSession.clear();
    }
    return Promise.reject(err);
  }
);

// ---------- anonymous public screening sessions ----------
// Opaque bearer token sent as X-Anon-Session. Kept in sessionStorage
// (tab-scoped, cleared on close) — never localStorage, never logged.
const ANON_KEY = 'aiscreenx_anon_session';

interface AnonSessionState { token: string; expires_at: string }

export const anonSession = {
  peek: (): string | null => {
    try {
      const raw = sessionStorage.getItem(ANON_KEY);
      if (!raw) return null;
      const s = JSON.parse(raw) as AnonSessionState;
      if (!s.token || (s.expires_at && new Date(s.expires_at).getTime() <= Date.now())) {
        sessionStorage.removeItem(ANON_KEY);
        return null;
      }
      return s.token;
    } catch {
      sessionStorage.removeItem(ANON_KEY);
      return null;
    }
  },
  clear: () => sessionStorage.removeItem(ANON_KEY),
  ensure: async (): Promise<string> => {
    const existing = anonSession.peek();
    if (existing) return existing;
    const { data } = await api.post<{ token: string; expires_at: string }>('/public/sessions');
    sessionStorage.setItem(ANON_KEY, JSON.stringify({ token: data.token, expires_at: data.expires_at } satisfies AnonSessionState));
    return data.token;
  },
};

// Attach the anonymous token to public API calls only; private endpoints
// keep using the JWT Authorization header and ignore this one.
api.interceptors.request.use((config) => {
  const url = config.url ?? '';
  if (url.includes('/public/')) {
    const t = anonSession.peek();
    if (t) config.headers['X-Anon-Session'] = t;
  }
  return config;
});

// ---------- auth ----------
export const authApi = {
  register: (body: { email: string; password: string; name: string; role: 'candidate' | 'recruiter' }) =>
    api.post<AuthResponse>('/auth/register', body).then((r) => r.data),
  login: (body: { email: string; password: string }) =>
    api.post<AuthResponse>('/auth/login', body).then((r) => r.data),
  me: () => api.get<{ user: User }>('/auth/me').then((r) => r.data.user),
};

// ---------- organizations ----------
export interface Org {
  id: number;
  name: string;
  my_role: string;
  created_at?: string | null;
}

export interface OrgMember {
  user_id: number;
  name: string | null;
  email: string | null;
  role: string;
  joined_at: string | null;
}

export interface OrgInvite {
  id: number;
  email: string;
  role: string;
  expires_at: string | null;
  expired?: boolean;
}

export const orgsApi = {
  list: () => api.get<{ organizations: Org[] }>('/orgs').then((r) => r.data.organizations),
  create: (name: string) => api.post<Org>('/orgs', { name }).then((r) => r.data),
  get: (id: number) =>
    api.get<Org & { members: OrgMember[] }>(`/orgs/${id}`).then((r) => r.data),
  createInvite: (orgId: number, email: string, role: string) =>
    api.post<{ id: number; token: string; email: string; role: string }>(`/orgs/${orgId}/invites`, { email, role }).then((r) => r.data),
  listInvites: (orgId: number) =>
    api.get<{ invites: OrgInvite[] }>(`/orgs/${orgId}/invites`).then((r) => r.data.invites),
  revokeInvite: (orgId: number, inviteId: number) =>
    api.delete(`/orgs/${orgId}/invites/${inviteId}`).then((r) => r.data),
  acceptInvite: (token: string) =>
    api.post<{ organization: Org; role: string }>('/orgs/invites/accept', { token }).then((r) => r.data),
  setMemberRole: (orgId: number, userId: number, role: string) =>
    api.patch<OrgMember>(`/orgs/${orgId}/members/${userId}`, { role }).then((r) => r.data),
  removeMember: (orgId: number, userId: number) =>
    api.delete(`/orgs/${orgId}/members/${userId}`).then((r) => r.data),
  analytics: (orgId: number) =>
    api.get<{ organization_id: number; total_jobs: number; total_applications: number; avg_score: number; by_status: Record<string, number> }>(`/orgs/${orgId}/analytics`).then((r) => r.data),
};

// ---------- ATS types ----------
export interface Job {
  id: number;
  title: string;
  description: string;
  location: string;
  status: 'open' | 'closed' | 'draft';
  required_skills: string[];
  min_years: number | null;
  created_at: string | null;
  application_count: number;
  avg_score: number;
}

export interface ApplicationSummary {
  id: number;
  job_id: number;
  job_title: string;
  candidate_name: string;
  candidate_email: string;
  resume_filename: string;
  score: number;
  status: string;
  recruiter_notes: string;
  skills: string[];
  experience_years: number | null;
  matched_skills: string[];
  missing_skills: string[];
  confidence: number | null;
  processing_status?: string;
  created_at: string | null;
}

export interface ApplicationDetail extends ApplicationSummary {
  match_result: Record<string, unknown>;
  parsed_profile_full: Record<string, unknown>;
  updated_at: string | null;
}

export interface ScoreComponent {
  component: string;
  key: string;
  score: number;
  weight: number;
}

export interface CompareCandidate {
  id: number;
  candidate_name: string;
  candidate_email: string;
  score: number;
  status: string;
  experience_years: number | null;
  confidence: number | null;
  matched_skills: string[];
  missing_skills: string[];
  preferred_skills_matched: string[];
  score_breakdown: ScoreComponent[];
  verdict?: string;
  extraction_limitations: string[];
}

export interface CompareResult {
  job_id: number;
  candidates: CompareCandidate[];
  skill_matrix: Record<string, Record<string, 'matched' | 'missing'>>;
}

export interface JobInsights {
  job_id: number;
  total_applications: number;
  by_status: Record<string, number>;
  score: { avg: number | null; min: number | null; max: number | null };
  avg_confidence: number | null;
  top_missing_skills: [string, number][];
  top_matched_skills: [string, number][];
}

export interface Analytics {
  total_jobs: number;
  total_applications: number;
  avg_score: number;
  by_status: Record<string, number>;
  per_job: { job_id: number; title: string; status: string; applications: number; avg_score: number; shortlisted: number }[];
}

export const atsApi = {
  createJob: (body: { title: string; description: string; location?: string; status?: string }) =>
    api.post<Job>('/ats/jobs', body).then((r) => r.data),
  listJobs: () => api.get<{ jobs: Job[] }>('/ats/jobs').then((r) => r.data.jobs),
  getJob: (id: number) => api.get<Job>(`/ats/jobs/${id}`).then((r) => r.data),
  updateJob: (id: number, body: { title: string; description: string; location?: string; status?: string }) =>
    api.patch<Job>(`/ats/jobs/${id}`, body).then((r) => r.data),
  screen: (jobId: number, files: File[]) => {
    const fd = new FormData();
    files.forEach((f) => fd.append('files', f));
    return api.post<{ screened: number; errors: { file: string; error: string }[]; ranked: ApplicationSummary[] }>(
      `/ats/jobs/${jobId}/screen`, fd
    ).then((r) => r.data);
  },
  listApplications: (jobId: number, params?: { status?: string; min_score?: number; sort?: string }) =>
    api.get<{ applications: ApplicationSummary[] }>(`/ats/jobs/${jobId}/applications`, { params }).then((r) => r.data.applications),
  getApplication: (id: number) => api.get<ApplicationDetail>(`/ats/applications/${id}`).then((r) => r.data),
  updateApplication: (id: number, body: { status?: string; notes?: string }) =>
    api.patch<ApplicationSummary>(`/ats/applications/${id}`, body).then((r) => r.data),
  apply: (jobId: number, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return api.post<ApplicationSummary>(`/ats/jobs/${jobId}/apply`, fd).then((r) => r.data);
  },
  myApplications: () => api.get<{ applications: ApplicationSummary[] }>('/ats/me/applications').then((r) => r.data.applications),
  exportCsv: (jobId: number) =>
    api.get(`/ats/jobs/${jobId}/export.csv`, { responseType: 'blob' }).then((r) => r.data as Blob),
  analytics: () => api.get<Analytics>('/ats/analytics').then((r) => r.data),
  compare: (jobId: number, ids: number[]) =>
    api.get<CompareResult>(`/ats/jobs/${jobId}/compare`, { params: { ids: ids.join(',') } }).then((r) => r.data),
  insights: (jobId: number) => api.get<JobInsights>(`/ats/jobs/${jobId}/insights`).then((r) => r.data),
  screenAsync: (jobId: number, files: File[]) => {
    const fd = new FormData();
    files.forEach((f) => fd.append('files', f));
    return api.post<{ batch_id: string; queued: { file: string; application_id: number; status: string }[]; skipped: { file: string; reason: string }[]; errors: { file: string; error: string }[] }>(
      `/ats/jobs/${jobId}/screen/async`, fd
    ).then((r) => r.data);
  },
  batchProcessing: (jobId: number, batchId?: string) =>
    api.get<{ job_id: number; batch_id: string | null; counts: Record<string, number>; total: number; items: { id: number; application_id: number; status: string; attempt_count: number; last_error_code: string | null }[] }>(
      `/ats/jobs/${jobId}/processing`, { params: batchId ? { batch_id: batchId } : {} }
    ).then((r) => r.data),
  appProcessing: (appId: number) =>
    api.get<{ application_id: number; status: string; processing: { status: string; attempt_count: number; last_error_code: string | null } | null }>(
      `/ats/applications/${appId}/processing`
    ).then((r) => r.data),
  retryProcessing: (appId: number) =>
    api.post<{ application_id: number; status: string }>(`/ats/applications/${appId}/processing/retry`).then((r) => r.data),
  listUsers: () => api.get<{ users: User[] }>('/ats/admin/users').then((r) => r.data.users),
  setUserRole: (id: number, role: string) =>
    api.patch<{ id: number; role: string }>(`/ats/admin/users/${id}/role`, { role }).then((r) => r.data),
};
// ---------- public runtime config ----------
export interface PublicConfig {
  uploads_enabled: boolean;
  demo_mode: boolean;
  malware_scanning?: 'disabled' | 'optional' | 'required' | 'unavailable_required';
}
export const getPublicConfig = () =>
  api.get<PublicConfig>('/config').then((r) => r.data);

// ---------- public anonymous screening ----------
export interface PublicScreening {
  id: number;
  filename: string;
  score: number;
  verdict?: string;
  job_description?: string;
  analysis?: Record<string, unknown>;
  created_at?: string | null;
  expires_at?: string | null;
}

export const publicApi = {
  ensureSession: () => anonSession.ensure(),
  screen: async (file: File, jobDescription: string): Promise<PublicScreening> => {
    await anonSession.ensure();
    const fd = new FormData();
    fd.append('file', file);
    fd.append('job_description', jobDescription);
    // Screening runs parse+score server-side; allow up to ~90s before aborting.
    const { data } = await api.post<PublicScreening>('/public/screenings', fd, { timeout: 90000 });
    return data;
  },
  list: async (): Promise<PublicScreening[]> => {
    await anonSession.ensure();
    const { data } = await api.get<{ screenings: PublicScreening[] }>('/public/screenings');
    return data.screenings;
  },
  get: async (id: number): Promise<PublicScreening> => {
    await anonSession.ensure();
    const { data } = await api.get<PublicScreening>(`/public/screenings/${id}`);
    return data;
  },
  remove: async (id: number): Promise<void> => {
    await anonSession.ensure();
    await api.delete(`/public/screenings/${id}`);
  },
  revoke: async (): Promise<void> => {
    if (!anonSession.peek()) return;
    try {
      await api.post('/public/sessions/revoke');
    } finally {
      anonSession.clear();
    }
  },
};

// ---------- public read-only recruiter demo (synthetic data) ----------
export interface DemoJob {
  id: string;
  title: string;
  location: string;
  status: string;
  description: string;
  required_skills: string[];
  min_years: number | null;
  application_count: number;
  demo: boolean;
  synthetic: boolean;
}

export interface DemoCandidateSummary {
  id: string;
  candidate_name: string;
  candidate_email: string;
  location?: string;
  resume_filename?: string;
  score: number;
  verdict?: string;
  confidence?: number;
  status: string;
  experience_years?: number | null;
  matched_skills: string[];
  missing_skills: string[];
  preferred_skills_matched: string[];
}

export interface DemoCandidateDetail extends DemoCandidateSummary {
  bio?: string;
  job_id: string;
  match_result: Record<string, unknown>;
}

export const demoApi = {
  jobs: () => api.get<{ jobs: DemoJob[] }>('/public/demo/jobs').then((r) => r.data.jobs),
  job: (slug: string) => api.get<DemoJob>(`/public/demo/jobs/${slug}`).then((r) => r.data),
  candidates: (slug: string) =>
    api.get<{ candidates: DemoCandidateSummary[] }>(`/public/demo/jobs/${slug}/candidates`).then((r) => r.data.candidates),
  candidate: (jobSlug: string, candSlug: string) =>
    api.get<DemoCandidateDetail>(`/public/demo/jobs/${jobSlug}/candidates/${candSlug}`).then((r) => r.data),
  analytics: () => api.get<Record<string, unknown>>('/public/demo/analytics').then((r) => r.data),
};

// ---------- resume builder & PDF generation (anonymous session) ----------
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
}
export interface ResumeDocumentMeta {
  id: number;
  filename: string;
  template: string;
  source_screening_id: number | null;
  document: ResumeDocument;
  has_pdf: boolean;
  created_at?: string | null;
  expires_at?: string | null;
}

export const resumeApi = {
  parse: async (file: File): Promise<ResumeDocument> => {
    await anonSession.ensure();
    const fd = new FormData();
    fd.append('file', file);
    const { data } = await api.post<{ document: ResumeDocument }>('/public/resume/parse', fd, { timeout: 90000 });
    return data.document;
  },
  suggestions: async (document: ResumeDocument, analysis?: Record<string, unknown> | null): Promise<ResumeSuggestion[]> => {
    await anonSession.ensure();
    const { data } = await api.post<{ suggestions: ResumeSuggestion[] }>(
      '/public/resume/suggestions', { document, analysis: analysis ?? null });
    return data.suggestions;
  },
  render: async (document: ResumeDocument, template: string, sourceScreeningId?: number | null): Promise<ResumeDocumentMeta> => {
    await anonSession.ensure();
    const { data } = await api.post<ResumeDocumentMeta>('/public/resume/documents',
      { document, template, source_screening_id: sourceScreeningId ?? null }, { timeout: 60000 });
    return data;
  },
  list: async (): Promise<ResumeDocumentMeta[]> => {
    await anonSession.ensure();
    const { data } = await api.get<{ documents: ResumeDocumentMeta[] }>('/public/resume/documents');
    return data.documents;
  },
  get: async (id: number): Promise<ResumeDocumentMeta> => {
    await anonSession.ensure();
    const { data } = await api.get<ResumeDocumentMeta>(`/public/resume/documents/${id}`);
    return data;
  },
  // PDFs require the X-Anon-Session header — fetch as blob, then the
  // caller turns it into an object URL for preview/download.
  downloadBlob: async (id: number): Promise<Blob> => {
    await anonSession.ensure();
    const { data } = await api.get<Blob>(`/public/resume/documents/${id}/download`,
      { responseType: 'blob' });
    return data;
  },
  remove: async (id: number): Promise<void> => {
    await anonSession.ensure();
    await api.delete(`/public/resume/documents/${id}`);
  },
};

// ---------- learning consent (optional) ----------
export interface ConsentPurposeInfo { status?: string; consent_version?: string }
export interface ConsentState {
  purposes: Record<string, string>;
  consents: Record<string, ConsentPurposeInfo>;
  consent_version: string;
}
export interface ContributionInfo {
  id: number;
  screening_id: number;
  purposes: string[];
  status: string;
  dataset_version?: string;
  created_at?: string | null;
}

export const consentApi = {
  state: async (): Promise<ConsentState> => {
    await anonSession.ensure();
    const { data } = await api.get<ConsentState>('/public/consents');
    return data;
  },
  set: async (purpose: string, action: 'grant' | 'decline' | 'withdraw'): Promise<ConsentState> => {
    await anonSession.ensure();
    const { data } = await api.post<ConsentState>('/public/consents', { purpose, action });
    return data;
  },
  contributions: async (): Promise<ContributionInfo[]> => {
    await anonSession.ensure();
    const { data } = await api.get<{ contributions: ContributionInfo[] }>('/public/contributions');
    return data.contributions;
  },
  removeContribution: async (id: number): Promise<void> => {
    await anonSession.ensure();
    await api.delete(`/public/contributions/${id}`);
  },
};
