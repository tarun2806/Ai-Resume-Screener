import path from 'path';
import { test, expect } from '@playwright/test';

const resumePath = path.join(import.meta.dirname, 'fixtures', 'strong.docx');

test.describe('Resume builder & PDF export', () => {
  test('parse → edit → suggestions → preview PDF', async ({ page }) => {
    await page.goto('/');
    await page.locator('#resume-builder').scrollIntoViewIfNeeded();
    await page.locator('#builder-resume').setInputFiles(resumePath);

    // Editor appears with parsed content
    const builder = page.locator('#resume-builder');
    await expect(builder.getByText('Professional summary', { exact: true })).toBeVisible({ timeout: 60_000 });
    await expect(builder.getByText('Section order')).toBeVisible();

    // Suggestions panel loads (may legitimately be sparse)
    await expect(builder.getByText('AI Suggestions', { exact: true })).toBeVisible({ timeout: 30_000 });

    // Preview renders a real PDF in the iframe
    await builder.getByRole('button', { name: /Preview PDF/i }).click();
    await expect(builder.locator('iframe[title="Resume PDF preview"]')).toBeVisible({ timeout: 60_000 });
  });

  test('builder is reachable from a screening result', async ({ page }) => {
    await page.goto('/');
    await page.locator('#resume-file').setInputFiles(resumePath);
    await page.locator('#job-description').fill(
      'Senior backend engineer role requiring Python, FastAPI, PostgreSQL, Docker and AWS experience with REST API design.');
    await page.getByRole('button', { name: /Analyse My Resume/i }).click();
    await expect(page.locator('#screening').getByText('Compatibility score')).toBeVisible({ timeout: 90_000 });

    await page.getByRole('button', { name: /Improve My Resume/i }).click();
    // Builder auto-parses the same file and lands in the editor
    await expect(page.locator('#resume-builder').getByText('Professional summary', { exact: true })).toBeVisible({ timeout: 60_000 });
  });
});
