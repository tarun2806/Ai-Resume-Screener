import { test, expect } from '@playwright/test';
import { uniqueEmail, registerUser } from './helpers';

test.describe('Password recovery', () => {
  test('forgot → dev token → reset → login with new password', async ({ page, request }) => {
    const email = uniqueEmail('reset');
    await registerUser(request, { email, password: 'old-password-1' });

    await page.goto('/');
    await page.getByRole('button', { name: 'Log In' }).first().click();
    await page.getByRole('button', { name: 'Forgot password?' }).click();

    await page.locator('input[type="email"]').fill(email);
    await page.getByRole('button', { name: 'Send reset link' }).click();
    await expect(page.getByText('reset link has been sent')).toBeVisible();

    // Dev backend returns the token in the response; the UI surfaces it.
    const tokenBox = page.locator('text=Dev mode — reset token');
    await expect(tokenBox).toBeVisible();
    const tokenText = await tokenBox.locator('code').innerText();
    expect(tokenText.length).toBeGreaterThan(20);

    await page.getByRole('button', { name: 'I have a reset token' }).click();
    await page.locator('input[placeholder="Token from your reset link"]').fill(tokenText);
    await page.locator('input[type="password"]').fill('new-password-2');
    await page.getByRole('button', { name: 'Update password' }).click();
    await expect(page.getByText('Password updated')).toBeVisible();

    // Back to login; old password fails, new password enters the workspace
    await page.getByRole('button', { name: 'Back to log in' }).click();
    const submit = page.locator('button[type="submit"]');
    await page.locator('input[type="email"]').fill(email);
    await page.locator('input[type="password"]').fill('old-password-1');
    await submit.click();
    await expect(page.getByText('Invalid email or password')).toBeVisible();

    await page.locator('input[type="password"]').fill('new-password-2');
    await submit.click();
    await expect(page.getByRole('button', { name: 'Log out' })).toBeVisible({ timeout: 15_000 });
  });
});
