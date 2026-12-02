import type { GroupId, Role, Snapshot } from "./types";

export const GROUPS: { id: GroupId; label: string }[] = [
  { id: "worldwide", label: "Worldwide" },
  { id: "europe", label: "Europe-wide" },
  { id: "countries", label: "Specific countries" },
  { id: "us", label: "US & Canada" },
  { id: "elsewhere", label: "Outside Europe & the US" },
  { id: "unclear", label: "Unclear" },
];

/** A first visit shows every group but Unclear: a cold visitor sees the whole list, each role placed in its group. */
export const DEFAULT_GROUPS: GroupId[] = ["worldwide", "europe", "countries", "us", "elsewhere"];
const NEW_DAYS = 7;
const STALE_HOURS = 48;
const DAY_MS = 86_400_000;

export interface Filters {
  groups: GroupId[];
  query: string;
  newOnly: boolean;
  showBroad: boolean;
}

/** YYYY-MM-DD of a date, in UTC (the dates jobwatch writes are UTC days). */
export function isoDay(d: Date): string {
  return d.toISOString().slice(0, 10);
}

/** New since the visitor's last visit. On a first visit, posted in the last 7 days (first seen, when the board
 * gives no date): jobwatch's first sight of an old posting does not make it new to anyone. */
export function isNew(role: Role, lastVisit: string | null, today: Date): boolean {
  if (lastVisit) return role.first_seen > lastVisit;
  return (role.posted || role.first_seen) >= isoDay(new Date(today.getTime() - NEW_DAYS * DAY_MS));
}

export function isStale(generated: string, now: Date): boolean {
  const t = Date.parse(generated);
  return Number.isFinite(t) && now.getTime() - t > STALE_HOURS * 3_600_000;
}

export function filterRoles(roles: Role[], f: Filters, lastVisit: string | null, today: Date): Role[] {
  const q = f.query.trim().toLowerCase();
  const on = new Set(f.groups);
  const kept = roles.filter((r) =>
    (f.showBroad || !r.broad)
    && r.groups.some((g) => on.has(g))
    && (!q || r.title.toLowerCase().includes(q) || r.company.toLowerCase().includes(q))
    && (!f.newOnly || isNew(r, lastVisit, today)));
  const fresh = new Map(kept.map((r) => [r, isNew(r, lastVisit, today)]));
  return kept.sort((a, b) =>
    Number(fresh.get(b)) - Number(fresh.get(a))
    || (b.first_seen > a.first_seen ? 1 : b.first_seen < a.first_seen ? -1 : 0)
    || (b.posted || "").localeCompare(a.posted || "")
    || a.title.localeCompare(b.title));
}

/** The day's snapshot. In development, without a real jobs.json, the synthetic sample is used. Vite answers a
 * missing file with index.html and HTTP 200, so a reply that is not JSON counts as missing too. */
export async function loadSnapshot(url = "jobs.json"): Promise<Snapshot> {
  const dev = import.meta.env.DEV && url === "jobs.json";
  let status = 0;
  try {
    const res = await fetch(url);              // index.html preloads jobs.json; this picks it up
    status = res.status;
    const type = res.headers?.get?.("content-type") ?? "";
    if (res.ok && !/html/i.test(type)) return (await res.json()) as Snapshot;
  } catch {
    // not JSON, or no network: handled below
  }
  if (dev) return loadSnapshot("jobs.sample.json");
  throw new Error(`${url}: HTTP ${status}`);
}

/** How many of these roles are in each group (a role in two groups counts in both). */
export function countByGroup(roles: Role[]): Record<GroupId, number> {
  const out = Object.fromEntries(GROUPS.map((g) => [g.id, 0])) as Record<GroupId, number>;
  for (const r of roles) for (const g of r.groups) if (g in out) out[g] += 1;
  return out;
}

/** Filters as they appear in the link: #/?g=europe,us&new=1&broad=1. */
export function filtersToHash(groups: GroupId[], newOnly: boolean, showBroad: boolean): string {
  const g = GROUPS.map((x) => x.id).filter((id) => groups.includes(id)).join(",");
  return `#/?g=${g}${newOnly ? "&new=1" : ""}${showBroad ? "&broad=1" : ""}`;
}

/** The filters a link carries, or null when it carries none. */
export function filtersFromHash(hash: string): { groups: GroupId[]; newOnly: boolean; showBroad: boolean } | null {
  const q = hash.split("?")[1];
  if (!q) return null;
  const p = new URLSearchParams(q);
  if (!p.has("g")) return null;
  const ids = new Set<string>(GROUPS.map((x) => x.id));
  return { groups: (p.get("g") ?? "").split(",").filter((g): g is GroupId => ids.has(g)),
    newOnly: p.get("new") === "1", showBroad: p.get("broad") === "1" };
}

export type SortKey = "new" | "where" | "company";

/** The list in the visitor's order. "new" is the default order filterRoles already gives (new first, then most
 * recent); "where" puts the most widely open groups first, newest within a group; "company" is A to Z. */
export function sortRoles(roles: Role[], key: SortKey): Role[] {
  if (key === "new") return roles;
  const rank = (r: Role) => Math.min(...r.groups.map((g) => GROUPS.findIndex((x) => x.id === g)).filter((i) => i >= 0), GROUPS.length);
  const by = key === "where"
    ? (a: Role, b: Role) => rank(a) - rank(b)
    : (a: Role, b: Role) => a.company.localeCompare(b.company);
  return [...roles].sort((a, b) => by(a, b) || (b.first_seen > a.first_seen ? 1 : b.first_seen < a.first_seen ? -1 : 0));
}
