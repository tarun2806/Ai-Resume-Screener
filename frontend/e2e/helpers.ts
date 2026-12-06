import type { APIRequestContext } from '@playwright/test';
import path from 'path';
import fs from 'fs';

// Dedicated e2e backend spawned by playwright.config webServer (isolated DB).
export const API = process.env.E2E_API_URL || 'http://127.0.0.1:8001/api/v1';
export const RESUME_FIXTURE = path.join(import.meta.dirname, 'fixtures', 'strong.docx');

export const TEST_JD =
  'We need a Senior Backend Engineer. Requirements: Python, FastAPI, PostgreSQL, ' +
  'Docker, REST API, 3+ years experience building backend services.';

let counter = 0;
export function uniqueEmail(tag = 'u'): string {
  counter += 1;
  return `${tag}${Date.now().toString(36)}${counter}@example.com`;
}

export interface TestUser {
  email: string;
  password: string;
  name: string;
  token: string;
  id: number;
}

export async function registerUser(
  request: APIRequestContext,
  opts: { email?: string; password?: string; name?: string } = {},
): Promise<TestUser> {
  const email = opts.email ?? uniqueEmail('u');
  const password = opts.password ?? 'e2e-password-123';
  const name = opts.name ?? 'E2E User';
  const res = await request.post(`${API}/auth/register`, {
    data: { email, password, name },
  });
  if (!res.ok()) throw new Error(`register failed: ${res.status()} ${await res.text()}`);
  const body = await res.json();
  return { email, password, name, token: body.token as string, id: body.user.id as number };
}

export function authHeaders(token: string) {
  return { Authorization: `Bearer ${token}` };
}

export async function uploadResume(
  request: APIRequestContext,
  token: string,
  fixture: string = RESUME_FIXTURE,
): Promise<{ id: number; filename: string }> {
  const res = await request.post(`${API}/applicant/resumes`, {
    headers: authHeaders(token),
    multipart: {
      file: {
        name: 'strong.docx',
        mimeType: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        buffer: fs.readFileSync(fixture),
      },
    },
    timeout: 90_000,
  });
  if (!res.ok()) throw new Error(`resume upload failed: ${res.status()} ${await res.text()}`);
  return res.json();
}
