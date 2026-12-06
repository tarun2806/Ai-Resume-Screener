# AI ScreenX — Frontend

React 19 + TypeScript + Vite + Tailwind CSS single-page application: the
applicant-facing UI for resume analysis, improvement suggestions and PDF
export. It talks only to the FastAPI backend — see the
[root README](../README.md) for full project setup.

## Responsibilities

- Landing page, registration/login (JWT in `sessionStorage`), password
  reset and email-verification flows.
- Workspace pages: Dashboard, Resume Analysis, Resume Builder (live
  section editor + preview), My Resumes, Document versions, Career
  Profile, Settings (incl. account deletion).
- Typed API client (`src/lib/api.ts`) — all `/api/v1/*` calls live here.

## Source layout

```
src/
├── App.tsx            # routing: landing → auth → workspace pages
├── lib/api.ts         # typed Axios client + token store
├── hooks/             # usePublicConfig (uploads/scanner status)
├── components/        # LandingPage, AnalysisResult, ResumeBuilder, ScannerStatusNote
├── pages/             # AuthPage, Dashboard, Analysis, Resumes, Editor,
│                      # Documents, Profile, Settings
└── index.css          # Tailwind entry (imported by main.tsx)
```

## Install & run

```bash
npm install
VITE_API_BASE_URL=http://localhost:8000/api/v1 npm run dev   # http://localhost:5173
```

`VITE_API_BASE_URL` is **required** for production builds — `vite.config.ts`
fails the build without it and rejects `localhost` values. It must point at
the backend's `/api/v1` base (absolute URL, or `/api/v1` behind a same-origin
proxy such as the docker `nginx.conf`).

## Scripts

```bash
npm run dev        # Vite dev server
npm run lint       # ESLint
npm run build      # tsc -b && vite build → dist/
npx playwright test  # e2e (config spins isolated API :8001 + web :5174)
```

## Testing

Playwright specs live in `e2e/` (fixtures include generated `.docx`
uploads). `playwright.config.ts` starts its own backend (`backend/`, port
8001, SQLite test DB) and this dev server (port 5174) — no manual servers
needed. CI runs the same suite on every push.

## Deployment

Built by Vercel per `vercel.json` at the repo root (`npm install` →
`npm run build` → serve `dist/` with SPA rewrites). Set
`VITE_API_BASE_URL` in the Vercel project env vars.
