import { test, expect } from '@playwright/test';
import path from 'path';
import { loginWithToken, API } from './helpers';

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

    await loginWithToken(page, token);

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

  test('public visitors see landing page; auth is optional', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByText('explainable AI').first()).toBeVisible();
    // Screening works without auth; sign-in is an optional affordance only
    await expect(page.getByPlaceholder('Email address')).toHaveCount(0);
    await expect(page.getByRole('button', { name: /create account|sign up/i })).toHaveCount(0);
    // The auth form itself is reachable and functional
    await page.getByRole('button', { name: 'Sign in', exact: true }).first().click();
    await expect(page.getByPlaceholder('Email address')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Create account' })).toHaveCount(0);
    await page.getByRole('button', { name: /Need an account\? Register/i }).click();
    await expect(page.getByRole('button', { name: 'Create account' })).toBeVisible();
  });

  test('upload controls hidden when uploads are disabled', async ({ page }) => {
    // Simulate the public-demo backend config
    await page.route('**/api/v1/config', (route) =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ uploads_enabled: false, demo_mode: true }),
      })
    );

    const email = `e2e-noupload-${Date.now()}@test.com`;
    const reg = await page.request.post(`${API}/auth/register`, {
      data: { email, password: 'password123', name: 'E2E NoUpload', role: 'recruiter' },
    });
    const { token } = await reg.json();
    await page.request.post(`${API}/ats/jobs`, {
      headers: { Authorization: `Bearer ${token}` },
      data: { title: 'E2E NoUpload Role', description: 'Senior engineer role requiring Python, FastAPI, PostgreSQL and Docker experience.', location: 'Remote' },
    });

    await loginWithToken(page, token);
    await expect(page.getByText('Jobs').first()).toBeVisible({ timeout: 15_000 });
    await page.getByText('E2E NoUpload Role').first().click();

    await expect(page.getByText('Uploads disabled in this environment')).toBeVisible({ timeout: 15_000 });
    await expect(page.getByTestId('sync-upload')).toHaveCount(0);
    await expect(page.getByTestId('async-upload')).toHaveCount(0);
    await expect(page.getByText('Upload Resumes')).toHaveCount(0);
  });
});
