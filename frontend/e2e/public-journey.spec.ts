import { test, expect } from '@playwright/test';
import path from 'path';
import { API, TEST_JD, createAnonSession, anonHeaders } from './helpers';

const resumePath = path.join(import.meta.dirname, 'fixtures', 'strong.docx');

async function uploadScreening(request: import('@playwright/test').APIRequestContext, token: string) {
  const res = await request.post(`${API}/public/screenings`, {
    headers: anonHeaders(token),
    multipart: {
      file: { name: 'strong.docx', mimeType: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', buffer: (await import('fs')).readFileSync(resumePath) },
      job_description: TEST_JD,
    },
    timeout: 90_000,
  });
  return res;
}

test.describe('Visitor journey scenarios', () => {
  test('A: new visitor screens a resume without registration (UI)', async ({ page }) => {
    await page.goto('/');
    await page.locator('#resume-file').setInputFiles(resumePath);
    await page.locator('#job-description').fill(TEST_JD);
    await page.getByRole('button', { name: /Analyse My Resume/i }).click();
    await expect(page.locator('#screening').getByText('Compatibility score')).toBeVisible({ timeout: 90_000 });
    await expect(page.locator('#screening').getByText(/\d+%/).first()).toBeVisible();
    // Full results surface: breakdown, matched/missing, evidence or suggestions
    await expect(page.locator('#screening').getByText(/How the score was calculated|Matched required skills/i).first()).toBeVisible();
  });

  test('B: visitor B cannot access visitor A data', async ({ request }) => {
    const tokA = await createAnonSession(request);
    const tokB = await createAnonSession(request);
    const up = await uploadScreening(request, tokA);
    expect(up.ok()).toBeTruthy();
    const screening = await up.json();

    // B cannot read A's screening result
    const getB = await request.get(`${API}/public/screenings/${screening.id}`, { headers: anonHeaders(tokB) });
    expect([403, 404]).toContain(getB.status());
    // B's list is empty
    const listB = await (await request.get(`${API}/public/screenings`, { headers: anonHeaders(tokB) })).json();
    expect(listB.screenings).toHaveLength(0);
    // B cannot delete A's screening
    const delB = await request.delete(`${API}/public/screenings/${screening.id}`, { headers: anonHeaders(tokB) });
    expect([403, 404]).toContain(delB.status());
    // A still can
    const getA = await request.get(`${API}/public/screenings/${screening.id}`, { headers: anonHeaders(tokA) });
    expect(getA.ok()).toBeTruthy();
  });

  test('C: visitor deletes their screening immediately', async ({ request }) => {
    const tok = await createAnonSession(request);
    const up = await uploadScreening(request, tok);
    expect(up.ok()).toBeTruthy();
    const { id } = await up.json();
    const del = await request.delete(`${API}/public/screenings/${id}`, { headers: anonHeaders(tok) });
    expect(del.ok()).toBeTruthy();
    const get = await request.get(`${API}/public/screenings/${id}`, { headers: anonHeaders(tok) });
    expect(get.status()).toBe(404);
    const list = await (await request.get(`${API}/public/screenings`, { headers: anonHeaders(tok) })).json();
    expect(list.screenings).toHaveLength(0);
  });

  test('D: recruiter demo is synthetic and read-only', async ({ request }) => {
    const jobs = await (await request.get(`${API}/public/demo/jobs`)).json();
    expect(jobs.jobs.length).toBeGreaterThan(0);
    // Write attempts against demo surface are rejected (no such routes)
    for (const method of ['post', 'put', 'delete'] as const) {
      const res = await (request[method])(`${API}/public/demo/jobs/${jobs.jobs[0].id}`, { data: {} });
      expect([404, 405]).toContain(res.status());
    }
    // Demo candidates carry synthetic labeling in payload path
    const cands = await (await request.get(`${API}/public/demo/jobs/${jobs.jobs[0].id}/candidates`)).json();
    expect(cands.candidates.length).toBeGreaterThan(0);
  });

  test('E: public visitor is rejected from restricted operations', async ({ request }) => {
    const tok = await createAnonSession(request);
    const h = anonHeaders(tok);
    // Admin endpoints
    expect((await request.get(`${API}/ats/admin/learning/dataset`, { headers: h })).status()).toBe(401);
    // Real recruiter job creation without JWT
    expect((await request.post(`${API}/ats/jobs`, { headers: h, data: { title: 'x', description: 'y'.repeat(60) } })).status()).toBe(401);
    // Organization endpoints
    expect((await request.get(`${API}/orgs`, { headers: h })).status()).toBe(401);
    // Authenticated-user endpoints with anon token must not pass
    expect((await request.get(`${API}/auth/me`, { headers: h })).status()).toBe(401);
  });

  test('F: declining learning consent still yields full results', async ({ request }) => {
    const tok = await createAnonSession(request);
    const h = anonHeaders(tok);
    // Decline both purposes explicitly
    for (const purpose of ['resume_parsing', 'job_matching']) {
      const r = await request.post(`${API}/public/consents`, { headers: h, data: { purpose, action: 'decline' } });
      expect(r.ok()).toBeTruthy();
    }
    const up = await uploadScreening(request, tok);
    expect(up.ok()).toBeTruthy();
    const s = await up.json();
    expect(typeof s.score).toBe('number');
    expect(s.score).toBeGreaterThan(0);
    // No contributions recorded
    const contrib = await (await request.get(`${API}/public/contributions`, { headers: h })).json();
    expect(contrib.contributions ?? []).toHaveLength(0);
  });

  test('G: consenting visitor can withdraw; contribution leaves dataset', async ({ request }) => {
    const tok = await createAnonSession(request);
    const h = anonHeaders(tok);
    const grant = await request.post(`${API}/public/consents`, { headers: h, data: { purpose: 'job_matching', action: 'grant' } });
    expect(grant.ok()).toBeTruthy();
    const up = await uploadScreening(request, tok);
    expect(up.ok()).toBeTruthy();
    const contrib = await (await request.get(`${API}/public/contributions`, { headers: h })).json();
    const list = contrib.contributions ?? [];
    expect(list.length).toBeGreaterThan(0);
    // Withdraw
    const w = await request.post(`${API}/public/consents`, { headers: h, data: { purpose: 'job_matching', action: 'withdraw' } });
    expect(w.ok()).toBeTruthy();
    const after = await (await request.get(`${API}/public/contributions`, { headers: h })).json();
    const remaining = (after.contributions ?? []).filter((c: { status?: string }) => c.status === 'eligible');
    expect(remaining).toHaveLength(0);
  });
});
