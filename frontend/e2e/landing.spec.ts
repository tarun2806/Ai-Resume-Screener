import { test, expect } from '@playwright/test';
import { loginViaUI, API } from './helpers';

test.describe('Landing page & demo experience', () => {
  test('landing page renders product story and demo section', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByText('explainable AI').first()).toBeVisible();
    await expect(page.getByText('Everything a modern ATS needs')).toBeVisible();
    await expect(page.getByText('How it works')).toBeVisible();
    await expect(page.getByText('Try the recruiter demo')).toBeVisible();
    // Demo credentials are disclosed on the page
    await expect(page.getByText('demo@aiscreenx.app')).toBeVisible();
    // Free-tier limitation disclosure
    await expect(page.getByText(/uploads are disabled/i)).toBeVisible();
  });

  test('demo login enters preloaded recruiter dashboard', async ({ page }) => {
    await page.goto('/');
    await page.getByRole('button', { name: 'Enter demo as recruiter' }).click();
    // Demo org jobs appear in the recruiter dashboard
    await expect(page.getByText('Senior Backend Engineer (Python)')).toBeVisible({ timeout: 20_000 });
    await expect(page.getByText('Machine Learning Engineer')).toBeVisible();
  });

  test('candidate can register and reach candidate portal', async ({ page }) => {
    const email = `e2e-cand-${Date.now()}@test.com`;
    const reg = await page.request.post(`${API}/auth/register`, {
      data: { email, password: 'password123', name: 'E2E Candidate', role: 'candidate' },
    });
    expect(reg.ok()).toBeTruthy();

    await loginViaUI(page, email, 'password123');
    // Candidate portal tabs render
    await expect(page.getByText('AI Analyzer').first()).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText('Browse Jobs').first()).toBeVisible();
    await expect(page.getByText('My Applications').first()).toBeVisible();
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

    // Fresh recruiter + job (backend still accepts uploads; the mock only
    // changes what the frontend renders)
    const email = `e2e-noupload-${Date.now()}@test.com`;
    const reg = await page.request.post(`${API}/auth/register`, {
      data: { email, password: 'password123', name: 'E2E NoUpload', role: 'recruiter' },
    });
    const { token } = await reg.json();
    await page.request.post(`${API}/ats/jobs`, {
      headers: { Authorization: `Bearer ${token}` },
      data: { title: 'E2E NoUpload Role', description: 'Senior engineer role requiring Python, FastAPI, PostgreSQL and Docker experience.', location: 'Remote' },
    });

    await loginViaUI(page, email, 'password123');
    await expect(page.getByText('Jobs').first()).toBeVisible({ timeout: 15_000 });
    await page.getByText('E2E NoUpload Role').first().click();

    // Upload buttons replaced by demo-mode notice; file inputs absent
    await expect(page.getByText('Uploads disabled — demo data only')).toBeVisible({ timeout: 15_000 });
    await expect(page.getByTestId('sync-upload')).toHaveCount(0);
    await expect(page.getByTestId('async-upload')).toHaveCount(0);
    await expect(page.getByText('Upload Resumes')).toHaveCount(0);
  });
});
