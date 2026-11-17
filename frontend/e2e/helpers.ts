import type { Page } from '@playwright/test';

export const API = 'http://localhost:8000/api/v1';

/** Navigate from the public landing page to the auth form. */
export async function gotoAuth(page: Page) {
  await page.goto('/');
  await page.getByRole('button', { name: 'Create your own account' }).click();
  await expect(page.getByPlaceholder('Email address')).toBeVisible();
}

export async function loginViaUI(page: Page, email: string, password: string) {
  await gotoAuth(page);
  await page.getByPlaceholder('Email address').fill(email);
  await page.getByPlaceholder('Password (min 8 chars)').fill(password);
  await page.locator('form').getByRole('button', { name: 'Sign In' }).click();
}
