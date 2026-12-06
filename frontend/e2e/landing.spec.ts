import { test, expect } from '@playwright/test';
import { API, uniqueEmail, registerUser } from './helpers';

test.describe('Public landing page', () => {
  test('renders informational product story with sign-up/log-in CTAs', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByRole('heading', { name: /explainable AI/i })).toBeVisible();
    await expect(page.getByText('How it works').first()).toBeVisible();
    await expect(page.getByText('About', { exact: true }).first()).toBeVisible();
    // CTAs route to auth — nothing executes analysis on the public page
    await expect(page.getByRole('button', { name: 'Get Started' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Log In' }).first()).toBeVisible();
    await expect(page.getByRole('button', { name: 'Sign Up' })).toBeVisible();
    await expect(page.getByRole('link', { name: /View on GitHub/i }).first()).toBeVisible();
    // No resume upload or analysis surface may exist publicly
    await expect(page.locator('#resume-file')).toHaveCount(0);
    await expect(page.locator('#job-description')).toHaveCount(0);
    await expect(page.locator('#resume-builder')).toHaveCount(0);
    await expect(page.locator('input[type="file"]')).toHaveCount(0);
    await expect(page.getByRole('button', { name: /Analyse My Resume|Analyze Resume/i })).toHaveCount(0);
  });

  test('sign-up opens registration and leads into the workspace', async ({ page }) => {
    await page.goto('/');
    await page.getByRole('button', { name: 'Sign Up' }).click();
    await expect(page.getByRole('heading', { name: 'Create your account' })).toBeVisible();
    await page.getByPlaceholder('Jane Doe').fill('E2E Applicant');
    await page.getByPlaceholder('you@example.com').fill(uniqueEmail('ui'));
    await page.getByPlaceholder('At least 8 characters').fill('e2e-password-123');
    await page.getByRole('button', { name: 'Create account' }).click();
    // Lands in the authenticated workspace
    await expect(page.locator('nav[aria-label="Workspace"]')
      .getByRole('button', { name: 'Dashboard', exact: true })).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole('heading', { name: /Welcome/ })).toBeVisible();
    // Log out returns to the public site
    await page.getByRole('button', { name: 'Log out' }).click();
    await expect(page.getByRole('heading', { name: /explainable AI/i })).toBeVisible();
  });

  test('log-in toggle works for returning users', async ({ page, request }) => {
    // register via API, then log in through the UI
    const u = await registerUser(request);
    await page.goto('/');
    await page.getByRole('button', { name: 'Log In' }).first().click();
    await expect(page.getByRole('heading', { name: 'Welcome back' })).toBeVisible();
    await page.getByPlaceholder('you@example.com').fill(u.email);
    await page.getByPlaceholder('At least 8 characters').fill(u.password);
    await page.getByRole('button', { name: 'Log in', exact: true }).click();
    await expect(page.getByRole('heading', { name: /Welcome/ })).toBeVisible({ timeout: 15_000 });
  });

  test('protected workspace is unreachable without an account', async ({ page }) => {
    await page.goto('/');
    // No workspace nav exists on the public page
    await expect(page.getByRole('button', { name: 'My Resumes' })).toHaveCount(0);
    await expect(page.getByRole('button', { name: 'Career Profile' })).toHaveCount(0);
    // Old anonymous endpoints are gone entirely
    const res = await page.request.post(`${API}/public/screenings`);
    expect(res.status()).toBe(404);
  });

  test('works on mobile viewport without horizontal overflow', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/');
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 5);
    expect(overflow).toBe(false);
    await expect(page.getByRole('button', { name: 'Get Started' })).toBeVisible();
  });
});
