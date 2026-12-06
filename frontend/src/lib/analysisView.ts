// Pure view helpers for analysis payloads — kept outside components so
// fast-refresh only sees component exports.

export const num = (v: unknown): number | null => (typeof v === 'number' && isFinite(v) ? v : null);
export const strArr = (v: unknown): string[] =>
  Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [];

export function educationText(v: unknown): string | null {
  if (v == null) return null;
  if (Array.isArray(v)) {
    const parts = v.map((e) => (typeof e === 'string' ? e : JSON.stringify(e))).filter(Boolean);
    return parts.length ? parts.join(' · ') : null;
  }
  return String(v);
}

export function scoreColor(score: number): string {
  if (score >= 85) return 'text-emerald-400';
  if (score >= 70) return 'text-cyan-300';
  if (score >= 50) return 'text-amber-400';
  return 'text-rose-400';
}
