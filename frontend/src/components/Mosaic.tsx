import { useId, useMemo } from "react";
import { apportion } from "../lib/format";
import type { AnalysisResult, World } from "../lib/types";

export interface MosaicGroup { group: string; reference: number; positive: number; negative: number; hpos: number; hneg: number; unknown: number }

const MAX_CELLS = 1500;

export function groupsFor(a: AnalysisResult, world: World | null): MosaicGroup[] {
  const mg = a.mosaic.groups ?? [];
  if (world && world.groups.length) {
    return world.groups.map((g) => ({ group: g.group, reference: g.reference, positive: g.observed_positive, negative: g.observed_negative,
      hpos: g.hypothetical_positive, hneg: g.hypothetical_negative, unknown: 0 }));
  }
  if (!world && mg.length) return mg.map((g) => ({ ...g, hpos: 0, hneg: 0 }));
  const N = a.mosaic.N ?? 0;
  const base = { group: "Population", reference: N, positive: a.mosaic.positive ?? 0, negative: a.mosaic.negative ?? 0 };
  return world ? [{ ...base, hpos: world.hypothetical_positive, hneg: world.hypothetical_negative, unknown: 0 }]
    : [{ ...base, hpos: 0, hneg: 0, unknown: a.mosaic.unknown ?? 0 }];
}

type Kind = "pos" | "neg" | "unk" | "hpos" | "hneg";
const FILL: Record<Kind, string> = { pos: "var(--c-pos)", neg: "var(--c-neg)", unk: "var(--c-unk)", hpos: "var(--c-hpos)", hneg: "var(--c-hneg)" };

export function Mosaic({ groups, cols = 50, label, focus }: { groups: MosaicGroup[]; cols?: number; label: string; focus?: string | null }) {
  const uid = useId().replace(/:/g, "");
  const N = groups.reduce((s, g) => s + g.reference, 0);
  const total = Math.min(N, MAX_CELLS);
  const scaled = total < N;
  const layout = useMemo(() => {
    const perGroup = apportion(groups.map((g) => g.reference), total);
    let y = 0;
    const blocks = groups.map((g, gi) => {
      const cells = perGroup[gi];
      const parts = apportion([g.positive, g.negative, g.hpos, g.hneg, g.unknown], cells);
      const kinds: Kind[] = [];
      (["pos", "neg", "hpos", "hneg", "unk"] as Kind[]).forEach((k, i) => { for (let j = 0; j < parts[i]; j++) kinds.push(k); });
      const rows = Math.ceil(cells / cols);
      const block = { g, kinds, top: y, rows };
      y += 18 + rows * 12 + 10;
      return block;
    });
    return { blocks, height: y };
  }, [groups, total, cols]);

  const W = cols * 12;
  return (
    <figure className="min-w-0">
      <svg viewBox={`0 0 ${W} ${layout.height}`} className="w-full h-auto" role="img" aria-label={label}>
        <defs>
          <pattern id={`s-${uid}`} width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="1.6" height="4" fill="#FFFFFF" opacity="0.75" />
          </pattern>
        </defs>
        {layout.blocks.map(({ g, kinds, top }) => {
          const dim = focus && focus !== g.group;
          return (
            <g key={g.group} opacity={dim ? 0.28 : 1}>
              <text x={0} y={top + 12} fontSize="11" fill="var(--c-ink)" fontWeight={600}>{g.group}</text>
              <text x={W} y={top + 12} fontSize="10.5" fill="var(--c-muted)" textAnchor="end">
                {g.reference.toLocaleString()} · obs {g.positive}+/{g.negative}− · {g.hpos || g.hneg ? `hyp ${g.hpos}+/${g.hneg}−` : `unknown ${g.unknown}`}
              </text>
              {kinds.map((k, i) => {
                const x = (i % cols) * 12, yy = top + 18 + Math.floor(i / cols) * 12;
                return (
                  <g key={i}>
                    <rect className="mosaic-cell" x={x} y={yy} width={10} height={10} rx={2} fill={FILL[k]} style={{ transitionDelay: `${(i % cols) * 6 + Math.floor(i / cols) * 10}ms` }} />
                    {(k === "hpos" || k === "hneg") && <rect x={x} y={yy} width={10} height={10} rx={2} fill={`url(#s-${uid})`} pointerEvents="none" />}
                    {k === "unk" && <circle cx={x + 5} cy={yy + 5} r={1.4} fill="#FFFFFF" pointerEvents="none" />}
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>
      {scaled && <figcaption className="text-[0.6875rem] text-muted mt-1">Display scaled: {total.toLocaleString()} cells represent {N.toLocaleString()} records (largest-remainder apportionment). Labels show exact counts.</figcaption>}
    </figure>
  );
}
