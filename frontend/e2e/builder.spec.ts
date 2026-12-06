import { test, expect, type Page } from '@playwright/test';
import path from 'path';
import { registerUser } from './helpers';

const resumePath = path.join(import.meta.dirname, 'fixtures', 'strong.docx');

const nav = (page: Page) => page.locator('nav[aria-label="Workspace"]');
const navBtn = (page: Page, name: string) =>
  nav(page).getByRole('button', { name, exact: true });

async function uiLogin(page: Page, email: string, password: string) {
  await page.goto('/');
  await page.getByRole('button', { name: 'Log In', exact: true }).first().click();
  await page.getByPlaceholder('you@example.com').fill(email);
  await page.getByPlaceholder('At least 8 characters').fill(password);
  await page.getByRole('button', { name: 'Log in', exact: true }).click();
  await expect(navBtn(page, 'Dashboard')).toBeVisible({ timeout: 15_000 });
}

test.describe('Authenticated workspace', () => {
  test('upload resume → analyse against JD → view result → improve in builder', async ({ page, request }) => {
    test.setTimeout(180_000);
    const u = await registerUser(request);
    await uiLogin(page, u.email, u.password);

    // My Resumes: upload
    await navBtn(page, 'My Resumes').click();
    await page.locator('input[type="file"]').setInputFiles(resumePath);
    await expect(page.getByText('strong.docx').first()).toBeVisible({ timeout: 60_000 });

    // Resume Analysis: select it, paste JD, run
    await navBtn(page, 'Resume Analysis').click();
    // index 0 is the "Select a resume…" placeholder; index 1 is the upload
    await page.locator('select').selectOption({ index: 1 });
    await expect(page.getByText(/Selected:.*strong\.docx/)).toBeVisible();
    await page.locator('textarea').fill(
      'Senior backend engineer role requiring Python, FastAPI, PostgreSQL, Docker and AWS experience with REST API design.');
    await page.getByRole('button', { name: /Analyse Resume|Run New Analysis/i }).click();
    await expect(page.getByText('Compatibility score')).toBeVisible({ timeout: 120_000 });
    await expect(page.getByText(/\d+%/).first()).toBeVisible();

    // Improve -> builder opens seeded with the parsed document
    await page.getByRole('button', { name: /Improve This Resume/i }).click();
    await expect(page.getByText('Professional summary', { exact: true })).toBeVisible({ timeout: 60_000 });
    await expect(page.getByText('Section order')).toBeVisible();
    await expect(page.getByText('AI Suggestions', { exact: true })).toBeVisible({ timeout: 30_000 });

    // Preview renders a real PDF
    await page.getByRole('button', { name: /Preview PDF/i }).click();
    await expect(page.locator('iframe[title="Resume PDF preview"]')).toBeVisible({ timeout: 60_000 });

    // Generated version appears under Versions
    await navBtn(page, 'Versions').click();
    await expect(page.getByRole('heading', { name: 'Generated Versions' })).toBeVisible();
    await expect(page.getByText(/\.pdf/i).first()).toBeVisible({ timeout: 15_000 });
  });

  test('profile page saves sections and dashboard reflects stats', async ({ page, request }) => {
    const u = await registerUser(request);
    await uiLogin(page, u.email, u.password);

    await navBtn(page, 'Career Profile').click();
    await expect(page.getByRole('heading', { name: 'Career Profile' })).toBeVisible();
    await page.getByRole('button', { name: 'Save profile' }).click();
    await expect(page.getByText('Profile saved.')).toBeVisible({ timeout: 10_000 });

    await navBtn(page, 'Dashboard').click();
    await expect(page.getByText('Saved resumes')).toBeVisible();
    await expect(page.getByText('Analyses run')).toBeVisible();
  });
});
