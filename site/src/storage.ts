import { DEFAULT_GROUPS, GROUPS } from "./roles";
import type { GroupId } from "./types";

export interface Prefs {
  groups: GroupId[];
  newOnly: boolean;
  showBroad: boolean;
  lastVisit: string | null;
}

const KEY = "jobwatch.prefs.v1";
const IDS = new Set<string>(GROUPS.map((g) => g.id));

export const DEFAULT_PREFS: Prefs = { groups: DEFAULT_GROUPS, newOnly: false, showBroad: false, lastVisit: null };

/** The visitor's saved choices. Storage can be missing or blocked (private windows): then the defaults apply. */
export function readPrefs(): Prefs {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) ?? "null");
    if (!raw || typeof raw !== "object") return DEFAULT_PREFS;
    return {
      groups: Array.isArray(raw.groups) ? raw.groups.filter((g: unknown) => typeof g === "string" && IDS.has(g)) : DEFAULT_GROUPS,
      newOnly: raw.newOnly === true,
      showBroad: raw.showBroad === true,
      lastVisit: typeof raw.lastVisit === "string" && /^\d{4}-\d{2}-\d{2}$/.test(raw.lastVisit) ? raw.lastVisit : null,
    };
  } catch {
    return DEFAULT_PREFS;
  }
}

export function writePrefs(p: Prefs): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(p));
  } catch {
    // blocked storage: choices last for this visit only
  }
}
