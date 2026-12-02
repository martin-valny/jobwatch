import { GROUPS } from "./roles";
import type { Role } from "./types";

export const REPO = "https://github.com/martin-valny/jobwatch";

const day = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
const fullDay = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const time = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "UTC" });

function parse(s: string): Date | null {
  if (!s) return null;
  const d = new Date(/^\d{4}-\d{2}-\d{2}$/.test(s) ? `${s}T00:00:00Z` : s);
  return Number.isNaN(d.getTime()) ? null : d;
}

/** "30 Nov", or "" when the board gave no date. */
export function shortDate(s: string): string {
  const d = parse(s);
  return d ? day.format(d) : "";
}

/** "29 Nov 2026". */
export function longDate(s: string): string {
  const d = parse(s);
  return d ? fullDay.format(d) : "";
}

/** "2 Dec 2026, 05:41 UTC". */
export function stamp(s: string): string {
  const d = parse(s);
  return d ? `${fullDay.format(d)}, ${time.format(d)} UTC` : "";
}

export function groupLabel(id: string): string {
  return GROUPS.find((g) => g.id === id)?.label ?? id;
}

/** Where a role can be done from, in words: the named countries, else its groups. */
export function whereWords(r: Role): string {
  const groups = r.groups.filter((g) => g !== "countries").map(groupLabel);
  const named = r.groups.includes("countries") && r.countries.length ? [r.countries.join(", ")] : [];
  return [...named, ...groups].join(" or ") || "Unclear";
}

export function plural(n: number, word: string): string {
  return `${n.toLocaleString("en-GB")} ${word}${n === 1 ? "" : "s"}`;
}

/** The address if it is a web address, else null: a job board's data must never put a script in a link. */
export function webUrl(url: string): string | null {
  return /^https?:\/\//i.test(url) ? url : null;
}
