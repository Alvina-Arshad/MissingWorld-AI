import { pct } from "../lib/format";

/** 0–100% axis with the identification interval, observed rate and decision threshold. */
export function BoundsBar({ lower, upper, observed, threshold, restricted, truth, height = 110 }: {
  lower: number; upper: number; observed?: number | null; threshold?: number | null;
  restricted?: [number, number] | null; truth?: number | null; height?: number;
}) {
  const W = 520, padX = 14, axisY = 40;
  const x = (v: number) => padX + v * (W - 2 * padX);
  const marks: { v: number; label: string; color: string; dash?: boolean; above: boolean }[] = [];
  if (threshold !== null && threshold !== undefined) marks.push({ v: threshold, label: `Threshold ${pct(threshold)}`, color: "var(--c-warn)", dash: true, above: true });
  if (observed !== null && observed !== undefined) marks.push({ v: observed, label: `Respondents ${pct(observed)}`, color: "var(--c-obs)", above: false });
  if (truth !== null && truth !== undefined) marks.push({ v: truth, label: `Hidden truth ${pct(truth)}`, color: "var(--c-pos)", above: false });
  // resolve label collisions on the same side by nudging horizontally
  const placed: { x: number; above: boolean }[] = [];
  const lx = marks.map((m) => {
    let px = x(m.v);
    for (const p of placed) if (p.above === m.above && Math.abs(p.x - px) < 130) px = p.x + (px >= p.x ? 130 : -130);
    px = Math.max(62, Math.min(W - 62, px));
    placed.push({ x: px, above: m.above });
    return px;
  });
  const desc = `Identification interval ${pct(lower)} to ${pct(upper)}` + (observed != null ? `; respondent rate ${pct(observed)}` : "") + (threshold != null ? `; threshold ${pct(threshold)}` : "");
  return (
    <svg viewBox={`0 0 ${W} ${height}`} className="w-full h-auto" role="img" aria-label={desc}>
      <line x1={x(0)} x2={x(1)} y1={axisY} y2={axisY} stroke="var(--c-line)" strokeWidth={8} strokeLinecap="round" />
      <rect x={x(lower)} y={axisY - 9} width={Math.max(2, x(upper) - x(lower))} height={18} rx={4} fill="var(--c-brand-soft)" stroke="var(--c-brand)" strokeWidth={1.2} />
      {restricted && <rect x={x(restricted[0])} y={axisY - 5} width={Math.max(2, x(restricted[1]) - x(restricted[0]))} height={10} rx={3} fill="var(--c-brand)" opacity={0.55} />}
      <text x={x(lower) + (lower < 0.08 ? 0 : -2)} y={axisY + 24} fontSize="11" textAnchor={lower < 0.08 ? "start" : "end"} fill="var(--c-ink2)" className="num">{pct(lower)}</text>
      <text x={x(upper) + (upper > 0.92 ? 0 : 2)} y={axisY + 24} fontSize="11" textAnchor={upper > 0.92 ? "end" : "start"} fill="var(--c-ink2)" className="num">{pct(upper)}</text>
      {[0, 0.25, 0.5, 0.75, 1].map((t) => <text key={t} x={x(t)} y={height - 4} fontSize="9.5" textAnchor="middle" fill="var(--c-muted)">{t * 100}%</text>)}
      {marks.map((m, i) => (
        <g key={m.label}>
          <line x1={x(m.v)} x2={x(m.v)} y1={m.above ? 16 : axisY - 12} y2={m.above ? axisY + 12 : axisY + 12} stroke={m.color} strokeWidth={2} strokeDasharray={m.dash ? "4 3" : undefined} />
          <text x={lx[i]} y={m.above ? 11 : axisY + 44} fontSize="11" fontWeight={600} textAnchor="middle" fill={m.color}>{m.label}</text>
        </g>
      ))}
    </svg>
  );
}
