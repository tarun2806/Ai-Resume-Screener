import type { Page, APIRequestContext } from '@playwright/test';

export const API = 'http://127.0.0.1:8000/api/v1';
export const ANON_HEADER = 'X-Anon-Session';

export const TEST_JD =
  'We need a Senior Backend Engineer. Requirements: Python, FastAPI, PostgreSQL, ' +
  'Docker, REST API, 3+ years experience building backend services.';

/** Create an anonymous public session; returns the X-Anon-Session token. */
export async function createAnonSession(request: APIRequestContext): Promise<string> {
  const res = await request.post(`${API}/public/sessions`);
  if (!res.ok()) throw new Error(`session create failed: ${res.status()}`);
  return (await res.json()).token as string;
}

/** Headers for authenticated anonymous public API calls. */
export function anonHeaders(token: string) {
  return { [ANON_HEADER]: token };
}

/**
 * Authenticate the page as a JWT user by injecting the token into
 * localStorage. The public UI intentionally exposes no login/signup,
 * so authenticated e2e flows set the session directly.
 */
export async function loginWithToken(page: Page, token: string) {
  await page.addInitScript((t) => localStorage.setItem('aiscreenx_token', t), token);
  await page.goto('/');
}
