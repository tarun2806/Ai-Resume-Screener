import { test, expect } from '@playwright/test';

test.describe('Public landing page', () => {
  test('renders product story, navigation, and required disclosures', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByRole('heading', { name: /explainable AI/i })).toBeVisible();
    await expect(page.getByText('How it works').first()).toBeVisible();
    // Required content: formats, privacy/retention, learning, limitations
    await expect(page.getByText(/PDF and DOCX/i).first()).toBeVisible();
    await expect(page.getByText(/30 days/i).first()).toBeVisible();
    await expect(page.getByText(/learning contribution/i).first()).toBeVisible();
    await expect(page.getByText(/Score limitations/i)).toBeVisible();
    // CTAs
    await expect(page.getByRole('link', { name: /Start Screening/i })).toBeVisible();
    await expect(page.getByRole('link', { name: /Explore Recruiter Screening/i })).toBeVisible();
    await expect(page.getByRole('link', { name: /View on GitHub/i }).first()).toBeVisible();
  });

  test('public navigation exposes sign-in but no forced auth', async ({ page }) => {
    await page.goto('/');
    const nav = page.locator('header nav').first();
    for (const label of ['Home', 'Resume Screening', 'Recruiter Screening', 'How It Works', 'About']) {
      await expect(nav.getByRole('link', { name: label, exact: true })).toBeVisible();
    }
    await expect(nav.getByRole('link', { name: /github/i })).toBeVisible();
    // A single optional sign-in affordance; no registration wall on landing
    await expect(nav.getByRole('button', { name: 'Sign in', exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: /sign up|create account|create your own/i })).toHaveCount(0);
    await expect(page.getByRole('link', { name: /sign up/i })).toHaveCount(0);
  });

  test('anchor navigation scrolls to sections', async ({ page }) => {
    await page.goto('/');
    await page.locator('header nav').first().getByRole('link', { name: 'Resume Screening', exact: true }).click();
    await expect(page.locator('#resume-file')).toBeVisible();
    await page.locator('header nav').first().getByRole('link', { name: 'About', exact: true }).click();
    await expect(page.locator('#about')).toBeInViewport();
  });

  test('screening form enforces validation before submit', async ({ page }) => {
    await page.goto('/');
    const submit = page.getByRole('button', { name: /Analyse My Resume/i });
    await expect(submit).toBeDisabled();
    await page.locator('#job-description').fill('too short');
    await expect(submit).toBeDisabled();
    await expect(page.locator('#jd-hint')).toContainText('more characters needed');
    await page.locator('#job-description').fill('a'.repeat(60));
    // Still disabled: no file selected
    await expect(submit).toBeDisabled();
  });

  test('recruiter screening renders sample read-only data', async ({ page }) => {
    await page.goto('/');
    await page.locator('#recruiter-screening').scrollIntoViewIfNeeded();
    // Demo scoring is CPU-bound; allow generous time
    await expect(page.locator('#recruiter-screening').getByText(/\d+%/).first()).toBeVisible({ timeout: 60_000 });
    await expect(page.locator('#recruiter-screening').getByText(/fictional|sample data/i).first()).toBeVisible();
    await expect(page.locator('#recruiter-screening').getByText(/read-only/i).first()).toBeVisible();

    // Regression: matched/missing skill chips must render real data from
    // match_result — evidence and skill lists must never both be empty.
    await page.locator('#recruiter-screening button', { hasText: /\d+%/ }).first().click();
    const matchedCol = page.locator('#recruiter-screening').getByText('Required skills matched', { exact: true }).locator('..');
    await expect(matchedCol).toBeVisible({ timeout: 60_000 });
    await expect(matchedCol.getByText('none detected')).toHaveCount(0);
    await expect(matchedCol.locator('span').nth(1)).toBeVisible();
  });

  test('works on mobile viewport without horizontal overflow', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/');
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 5);
    expect(overflow).toBe(false);
    await expect(page.locator('header nav[aria-label="Primary mobile"]')).toBeVisible();
    await expect(page.getByRole('link', { name: /Start Screening/i })).toBeVisible();
  });
});
