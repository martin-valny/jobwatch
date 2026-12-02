import { feature } from "topojson-client";
import type { FeatureCollection, Geometry } from "geojson";
import type { GeometryCollection, Topology } from "topojson-specification";
import world from "world-atlas/countries-110m.json";
import type { GroupId } from "../types";

type Props = { name: string };

/** Natural Earth 110m countries (public domain), Antarctica and features without an ISO id left out. */
const topo = world as unknown as Topology<{ countries: GeometryCollection<Props> }>;
export const COUNTRIES = (feature(topo, topo.objects.countries) as FeatureCollection<Geometry, Props>).features
  .filter((f) => f.id !== undefined && f.id !== "010");

export const ALL_LAND_IDS = new Set(COUNTRIES.map((f) => String(f.id)));

const ID_BY_NAME = new Map(COUNTRIES.map((f) => [f.properties.name, String(f.id)]));

/** EU and EEA, the UK, Switzerland, the Western Balkans, Ukraine and Moldova (ISO 3166-1 numeric). */
export const EUROPE_IDS = new Set([
  "040", "056", "100", "191", "196", "203", "208", "233", "246", "250", "276", "300", "348", "372", "380", "428",
  "440", "442", "528", "616", "620", "642", "703", "705", "724", "752", "352", "578", "826", "756", "008", "070",
  "807", "688", "499", "804", "498",
]);
const US_CANADA_IDS = new Set(["840", "124"]);

/** The countries a role or a group covers, as map ids. Unknown country names are ignored. */
export function shadedIds(groups: GroupId[], countries: string[]): Set<string> {
  const out = new Set<string>();
  const add = (ids: Iterable<string>) => { for (const id of ids) out.add(id); };
  for (const g of groups) {
    if (g === "worldwide") add(ALL_LAND_IDS);
    else if (g === "europe") add(EUROPE_IDS);
    else if (g === "us") add(US_CANADA_IDS);
    else if (g === "elsewhere") add([...ALL_LAND_IDS].filter((id) => !EUROPE_IDS.has(id) && !US_CANADA_IDS.has(id)));
    else if (g === "countries") add(countries.map((c) => ID_BY_NAME.get(c)).filter((id): id is string => !!id));
  }
  return out;
}

/** Europe is too small to read on a world map this size: zoom in when everything shaded is in Europe. */
export function mapFocus(groups: GroupId[]): "world" | "europe" {
  return groups.length > 0 && groups.every((g) => g === "europe" || g === "countries") ? "europe" : "world";
}
