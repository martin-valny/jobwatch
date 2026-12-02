// Generates src/map/dots.json: the dotted world map's dots, one per 2.5° grid point on land, with the ISO numeric
// id of the country it falls in. Run once (node scripts/make-dots.mjs); the output is committed.
import { readFileSync, writeFileSync } from "node:fs";
import { geoBounds, geoContains } from "d3-geo";
import { feature } from "topojson-client";

const STEP = 2.5, TOP = 78, BOTTOM = -58, PX = 5;
const world = JSON.parse(readFileSync(new URL("../node_modules/world-atlas/countries-110m.json", import.meta.url)));
const countries = feature(world, world.objects.countries).features
  .filter((f) => f.id !== undefined && f.id !== "010")
  .map((f) => ({ f, id: String(f.id), b: geoBounds(f) }));

const inBox = ([[w, s], [e, n]], lon, lat) => lat >= s && lat <= n && (w <= e ? lon >= w && lon <= e : lon >= w || lon <= e);
const dots = [];
for (let r = 0, lat = TOP; lat >= BOTTOM; r++, lat -= STEP) {
  for (let c = 0, lon = -180 + STEP / 2; lon < 180; c++, lon += STEP) {
    const hit = countries.find((k) => inBox(k.b, lon, lat) && geoContains(k.f, [lon, lat]));
    if (hit) dots.push([c * PX + PX / 2, r * PX + PX / 2, hit.id]);
  }
}
const W = Math.round(360 / STEP) * PX, H = (Math.floor((TOP - BOTTOM) / STEP) + 1) * PX;
writeFileSync(new URL("../src/map/dots.json", import.meta.url), JSON.stringify({ w: W, h: H, dots }));
console.log(`${dots.length} dots, ${W}x${H}`);
