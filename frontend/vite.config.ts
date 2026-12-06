import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig(({ command }) => {
  // Production builds must declare the API base explicitly. Without this
  // guard the bundle silently falls back to http://localhost:8000 and the
  // deployed site cannot reach the backend.
  if (command === 'build' && !process.env.VITE_API_BASE_URL) {
    throw new Error(
      'VITE_API_BASE_URL is required for production builds ' +
      '(e.g. https://api.example.com/api/v1 or /api/v1 behind a proxy). ' +
      'Set it in the environment or CI secrets.'
    )
  }

  return {
    plugins: [react()],
  }
})
