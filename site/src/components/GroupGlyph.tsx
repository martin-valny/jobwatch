import type { GroupId } from "../types";

/** How much of a ring is filled says how widely a role is open: full worldwide, three quarters Europe-wide,
 * half specific countries, a quarter US & Canada, a centre dot elsewhere, a dashed ring when unclear. */
const SWEEP: Partial<Record<GroupId, number>> = { worldwide: 1, europe: 0.75, countries: 0.5, us: 0.25 };

function wedge(fraction: number): string {
  if (fraction >= 1) return "M7 2.5a4.5 4.5 0 1 1 0 9a4.5 4.5 0 1 1 0-9Z";
  const a = fraction * 2 * Math.PI;
  const x = 7 + 4.5 * Math.sin(a), y = 7 - 4.5 * Math.cos(a);
  return `M7 7V2.5A4.5 4.5 0 ${fraction > 0.5 ? 1 : 0} 1 ${x.toFixed(2)} ${y.toFixed(2)}Z`;
}

export function GroupGlyph({ group, className }: { group: GroupId; className?: string }) {
  const sweep = SWEEP[group];
  return (
    <svg className={className ? `glyph ${className}` : "glyph"} viewBox="0 0 14 14" width="14" height="14" aria-hidden="true" data-glyph={group}>
      <circle cx="7" cy="7" r="6" fill="none" stroke="currentColor" strokeWidth="1.25"
        strokeDasharray={group === "unclear" ? "2 2" : undefined} />
      {sweep !== undefined && <path d={wedge(sweep)} fill="currentColor" />}
      {group === "elsewhere" && <circle cx="7" cy="7" r="2" fill="currentColor" />}
    </svg>
  );
}
