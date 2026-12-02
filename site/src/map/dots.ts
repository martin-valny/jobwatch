import data from "./dots.json";
import { shadedIds } from "./regions";
import type { GroupId } from "../types";

export type Dot = [x: number, y: number, id: string];

/** The dotted world map: one dot per 2.5° on land (scripts/make-dots.mjs), in a DOT_W × DOT_H frame. */
export const DOTS = data.dots as Dot[];
export const DOT_W = data.w;
export const DOT_H = data.h;

/** Indexes of the dots in the countries the groups (and named countries) cover. */
export function litDots(groups: GroupId[], countries: string[]): Set<number> {
  const ids = shadedIds(groups, countries);
  const out = new Set<number>();
  DOTS.forEach(([, , id], i) => { if (ids.has(id)) out.add(i); });
  return out;
}

/** Most specific first: a dot covered by several groups takes the colour of the narrowest one. */
const PRECEDENCE: GroupId[] = ["countries", "europe", "us", "elsewhere", "worldwide"];

/** Each lit dot's group, for its colour: Europe-wide dots blue over a faint worldwide wash, and so on. */
export function dotGroups(groups: GroupId[], countries: string[]): Map<number, GroupId> {
  const out = new Map<number, GroupId>();
  for (const g of [...PRECEDENCE].reverse()) {
    if (!groups.includes(g)) continue;
    const ids = shadedIds([g], countries);
    DOTS.forEach(([, , id], i) => { if (ids.has(id)) out.set(i, g); });
  }
  return out;
}
