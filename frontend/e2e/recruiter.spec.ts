import { test, expect } from '@playwright/test';
import path from 'path';
import { loginViaUI, API } from './helpers';

const JD = 'We need a Senior Backend Engineer. Requirements: Python, FastAPI, PostgreSQL, Docker, REST API, 3+ years experience building backend services.';

test.describe('Recruiter intelligence workflow', () => {
  test('register → create job → screen resumes → compare → AI score breakdown', async ({ page }) => {
    // Self-sufficient setup: fresh recruiter + job via API
    const email = `e2e-rec-${Date.now()}@test.com`;
    const reg = await page.request.post(`${API}/auth/register`, {
      data: { email, password: 'password123', name: 'E2E Recruiter', role: 'recruiter' },
    });
    expect(reg.ok()).toBeTruthy();
    const { token } = await reg.json();
    const auth = { Authorization: `Bearer ${token}` };

    const job = await page.request.post(`${API}/ats/jobs`, {
      headers: auth,
      data: { title: 'E2E Backend Role', description: JD, location: 'Remote' },
    });
    expect(job.ok()).toBeTruthy();

    await loginViaUI(page, email, 'password123');

    // Recruiter dashboard
    await expect(page.getByText('Jobs').first()).toBeVisible({ timeout: 15_000 });
    await page.getByText('E2E Backend Role').first().click();
    await expect(page.getByText('Upload Resumes')).toBeVisible();

    // Upload two resumes through the real file input
    await page.getByTestId('sync-upload').setInputFiles(path.join(import.meta.dirname, 'fixtures', 'strong.docx'));
    await expect(page.getByText(/Screened \d+ resume/)).toBeVisible({ timeout: 30_000 });
    await page.getByTestId('sync-upload').setInputFiles(path.join(import.meta.dirname, 'fixtures', 'strong2.docx'));
    await expect(page.getByText(/Screened \d+ resume/)).toBeVisible({ timeout: 30_000 });

    // Insights strip renders funnel data
    await expect(page.getByText('avg score').first()).toBeVisible();

    // Compare: select two candidates via checkboxes, then run comparison
    const boxes = page.locator('input[type="checkbox"][title="Select for comparison"]');
    await expect(boxes).toHaveCount(2, { timeout: 15_000 });
    await boxes.nth(0).check();
    await boxes.nth(1).check();
    await page.getByRole('button', { name: /Compare \(2\)/ }).click();

    await expect(page.getByText('Candidate comparison')).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText('Skill coverage matrix')).toBeVisible();

    // Close comparison, expand a candidate -> AI score breakdown
    await page.getByText('Candidate comparison').locator('..').locator('button').last().click();
    const e2eRow = page.locator('div.space-y-2 > div', { hasText: 'E2E Tester' });
    await e2eRow.locator('button').last().click();

    await expect(page.getByText('Score formula (weighted)')).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText('Extraction limitations')).toBeVisible();
    await expect(page.getByText('Resume evidence')).toBeVisible();
  });

  test('unauthenticated users see the landing page, then auth', async ({ page }) => {
    await page.goto('/');
    // Landing page is the public entry point
    await expect(page.getByText('explainable AI').first()).toBeVisible();
    await expect(page.getByRole('button', { name: 'Explore the live demo' })).toBeVisible();
    // Auth form is one click away
    await page.getByRole('button', { name: 'Create your own account' }).click();
    await expect(page.getByPlaceholder('Email address')).toBeVisible();
    await expect(page.locator('form').getByRole('button', { name: 'Sign In' })).toBeVisible();
  });
});
