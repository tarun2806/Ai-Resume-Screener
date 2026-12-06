import { test, expect } from '@playwright/test';
import {
  API, TEST_JD, authHeaders, registerUser, uniqueEmail, uploadResume,
} from './helpers';

const MINIMAL_DOC = {
  name: 'E2E User', email: 'e2e@test.dev', phone: null, location: null,
  links: [], summary: 'Backend engineer.', skills: ['Python', 'FastAPI'],
  experience: [{ title: 'Engineer', subtitle: 'Acme', dates: '2020 - Present', bullets: ['Built APIs'] }],
  projects: [], education: [{ degree: 'BSc', institution: 'State U', year: '2019', raw: 'BSc State U 2019' }],
  certifications: [], section_order: ['summary', 'skills', 'experience', 'projects', 'education', 'certifications'],
  incomplete_sections: [],
};

test.describe('Applicant API journey', () => {
  test('protected endpoints reject unauthenticated callers', async ({ request }) => {
    for (const path of ['/profile', '/applicant/resumes', '/applicant/analyses', '/applicant/documents']) {
      expect((await request.get(`${API}${path}`)).status()).toBe(401);
    }
    expect((await request.post(`${API}/applicant/account/delete`)).status()).toBe(404);
  });

  test('register → profile → resumes → analysis → document → delete account', async ({ request }) => {
    const u = await registerUser(request, { name: 'Journey User' });
    const h = authHeaders(u.token);

    // me + applicant-only role
    const me = await (await request.get(`${API}/auth/me`, { headers: h })).json();
    expect(me.user.email).toBe(u.email);
    expect(me.user.role).toBe('applicant');

    // profile: empty skeleton then partial update
    const empty = await (await request.get(`${API}/profile`, { headers: h })).json();
    expect(empty.completion_pct).toBe(0);
    const put = await request.put(`${API}/profile`, {
      headers: h,
      data: { sections: { personal: { full_name: 'Journey User' }, skills: { items: ['Python'] } } },
    });
    expect(put.ok()).toBeTruthy();
    const prof = await put.json();
    expect(prof.completion_pct).toBeGreaterThan(0);
    expect(prof.sections.personal.full_name).toBe('Journey User');

    // resume library: upload two, rename, default, download, delete one
    const r1 = await uploadResume(request, u.token);
    const r2 = await uploadResume(request, u.token);
    expect(r1.id).not.toBe(r2.id);

    const list = await (await request.get(`${API}/applicant/resumes`, { headers: h })).json();
    expect(list.resumes).toHaveLength(2);

    const renamed = await request.patch(`${API}/applicant/resumes/${r1.id}`, {
      headers: h, data: { filename: 'primary-resume.docx' },
    });
    expect(renamed.ok()).toBeTruthy();
    expect((await renamed.json()).filename).toBe('primary-resume.docx');

    await request.patch(`${API}/applicant/resumes/${r2.id}`, { headers: h, data: { is_default: true } });
    const after = await (await request.get(`${API}/applicant/resumes`, { headers: h })).json();
    expect(after.resumes.find((r: { id: number }) => r.id === r2.id).is_default).toBe(true);

    const dl = await request.get(`${API}/applicant/resumes/${r1.id}/download`, { headers: h });
    expect(dl.ok()).toBeTruthy();
    expect((await dl.body()).length).toBeGreaterThan(1000);

    // analysis against the library resume
    const an = await request.post(`${API}/applicant/analyses`, {
      headers: h,
      multipart: { resume_id: String(r1.id), job_description: TEST_JD },
      timeout: 90_000,
    });
    expect(an.status()).toBe(201);
    const analysis = await an.json();
    expect(typeof analysis.score).toBe('number');
    expect(analysis.resume_id).toBe(r1.id);
    expect(analysis.scoring_version).toBeTruthy();
    expect(analysis.analysis).toBeTruthy();

    // history list + fetch snapshot
    const hist = await (await request.get(`${API}/applicant/analyses`, { headers: h })).json();
    expect(hist.analyses.length).toBe(1);
    const full = await (await request.get(`${API}/applicant/analyses/${analysis.id}`, { headers: h })).json();
    expect(full.job_description).toBe(TEST_JD);

    // render a document version linked to the analysis
    const doc = await request.post(`${API}/applicant/documents`, {
      headers: h,
      data: { document: MINIMAL_DOC, template: 'ats', resume_id: r1.id,
              source_analysis_id: analysis.id, kind: 'ai_improved' },
      timeout: 60_000,
    });
    expect(doc.status()).toBe(201);
    const docMeta = await doc.json();
    expect(docMeta.has_pdf).toBe(true);
    expect(docMeta.kind).toBe('ai_improved');

    const docs = await (await request.get(`${API}/applicant/documents`, { headers: h })).json();
    expect(docs.documents.length).toBe(1);
    const pdf = await request.get(`${API}/applicant/documents/${docMeta.id}/download`, { headers: h });
    expect(pdf.ok()).toBeTruthy();
    expect(pdf.headers()['content-type']).toContain('pdf');

    // delete resume still referenced -> allowed? spec: originals immutable,
    // analyses keep snapshots. Just verify delete works and analysis remains.
    await request.delete(`${API}/applicant/resumes/${r2.id}`, { headers: h });
    const hist2 = await (await request.get(`${API}/applicant/analyses`, { headers: h })).json();
    expect(hist2.analyses.length).toBe(1);

    // account deletion removes everything and kills the token
    const del = await request.delete(`${API}/applicant/account`, { headers: h });
    expect(del.ok()).toBeTruthy();
    expect((await request.get(`${API}/auth/me`, { headers: h })).status()).toBe(401);
    expect((await request.get(`${API}/applicant/resumes`, { headers: h })).status()).toBe(401);
    // fresh login with same email must fail — user row is gone
    const relogin = await request.post(`${API}/auth/login`, {
      data: { email: u.email, password: u.password },
    });
    expect(relogin.status()).toBe(401);
  });

  test('cross-user isolation: B cannot reach A resources', async ({ request }) => {
    const a = await registerUser(request, { name: 'User A' });
    const b = await registerUser(request, { name: 'User B' });
    const ha = authHeaders(a.token);
    const hb = authHeaders(b.token);

    const ra = await uploadResume(request, a.token);
    const an = await request.post(`${API}/applicant/analyses`, {
      headers: ha,
      multipart: { resume_id: String(ra.id), job_description: TEST_JD },
      timeout: 90_000,
    });
    const analysis = await an.json();

    const doc = await request.post(`${API}/applicant/documents`, {
      headers: ha,
      data: { document: MINIMAL_DOC, template: 'ats', resume_id: ra.id },
      timeout: 60_000,
    });
    const docMeta = await doc.json();

    // every read/write/delete path must 404 for B
    for (const probe of [
      request.get(`${API}/applicant/resumes/${ra.id}`, { headers: hb }),
      request.get(`${API}/applicant/resumes/${ra.id}/download`, { headers: hb }),
      request.patch(`${API}/applicant/resumes/${ra.id}`, { headers: hb, data: { filename: 'x' } }),
      request.delete(`${API}/applicant/resumes/${ra.id}`, { headers: hb }),
      request.get(`${API}/applicant/analyses/${analysis.id}`, { headers: hb }),
      request.delete(`${API}/applicant/analyses/${analysis.id}`, { headers: hb }),
      request.get(`${API}/applicant/documents/${docMeta.id}`, { headers: hb }),
      request.get(`${API}/applicant/documents/${docMeta.id}/download`, { headers: hb }),
      request.delete(`${API}/applicant/documents/${docMeta.id}`, { headers: hb }),
    ]) {
      expect([404]).toContain((await probe).status());
    }
    // B's lists stay empty
    expect((await (await request.get(`${API}/applicant/resumes`, { headers: hb })).json()).resumes).toHaveLength(0);
    expect((await (await request.get(`${API}/applicant/analyses`, { headers: hb })).json()).analyses).toHaveLength(0);
    // A unaffected
    expect((await request.get(`${API}/applicant/resumes/${ra.id}`, { headers: ha })).ok()).toBeTruthy();
  });

  test('duplicate email rejected; weak password rejected', async ({ request }) => {
    const email = uniqueEmail('dup');
    await registerUser(request, { email });
    const again = await request.post(`${API}/auth/register`, {
      data: { email, password: 'e2e-password-123', name: 'Dup' },
    });
    expect(again.status()).toBe(409);
    const weak = await request.post(`${API}/auth/register`, {
      data: { email: uniqueEmail('weak'), password: 'short', name: 'W' },
    });
    expect(weak.status()).toBe(422);
  });
});
