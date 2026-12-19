export const pct = (x: number | null | undefined, d = 1) => (x === null || x === undefined || Number.isNaN(x) ? "—" : `${(x * 100).toFixed(d)}%`);
export const int = (x: number | null | undefined) => (x === null || x === undefined ? "—" : x.toLocaleString("en-US"));
export const opText: Record<string, string> = { ">=": "≥", ">": ">", "<=": "≤", "<": "<" };

/** Largest-remainder apportionment: split `total` cells among counts so cells sum exactly to `total`. */
export function apportion(counts: number[], total: number): number[] {
  const sum = counts.reduce((a, b) => a + b, 0);
  if (sum === 0) return counts.map(() => 0);
  const raw = counts.map((c) => (c * total) / sum);
  const base = raw.map(Math.floor);
  let rem = total - base.reduce((a, b) => a + b, 0);
  const order = raw.map((r, i) => [r - base[i], i] as const).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
  for (const [, i] of order) { if (rem <= 0) break; base[i] += 1; rem -= 1; }
  return base;
}

export const humanStatus = (s: string) => s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
