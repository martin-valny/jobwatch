import { useId } from "react";
import { geoEquirectangular, geoPath } from "d3-geo";
import type { Feature, Polygon } from "geojson";
import { COUNTRIES } from "./regions";

const W = 360;
const H = 168;

/** Europe from the Azores to the Urals, as an atlas inset would frame it. */
const EUROPE_FRAME: Feature<Polygon> = {
  type: "Feature", properties: {},
  geometry: { type: "Polygon", coordinates: [[[-25, 34], [-25, 71], [45, 71], [45, 34], [-25, 34]]] },
};

function project(focus: "world" | "europe") {
  const projection = geoEquirectangular();
  if (focus === "world") projection.fitExtent([[2, 2], [W - 2, H - 2]], { type: "FeatureCollection", features: COUNTRIES });
  else projection.fitExtent([[0, 0], [W, H]], EUROPE_FRAME);
  const toPath = geoPath(projection);
  return COUNTRIES.map((f) => ({ id: String(f.id), d: toPath(f) ?? "" }));
}

// Projected once: every map on the page shares these paths and only changes which ones are shaded.
const PATHS = { world: project("world"), europe: project("europe") };

interface Props {
  shaded: Set<string>;
  /** Shaded more lightly: "some of these" (the legend's specific-countries entry). */
  partial?: Set<string>;
  /** Hatched instead of shaded: the region is not known. */
  hatched?: boolean;
  focus?: "world" | "europe";
  title: string;
  className?: string;
}

/** A small locator map: the world, or Europe as an inset, with the area a group or a role covers shaded. */
export function WorldMap({ shaded, partial, hatched = false, focus = "world", title, className }: Props) {
  const ids = useId();
  const pattern = `${ids}-hatch`;
  const clip = `${ids}-clip`;
  const fill = (id: string) =>
    hatched ? `url(#${pattern})` : shaded.has(id) ? "var(--map-hit)" : partial?.has(id) ? "var(--map-part)" : "var(--map-land)";
  return (
    <svg className={className} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title || undefined}
      aria-hidden={title ? undefined : true} preserveAspectRatio="xMidYMid meet">
      <defs>
        <clipPath id={clip}><rect width={W} height={H} /></clipPath>
        {hatched && (
          <pattern id={pattern} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="6" height="6" fill="var(--map-land)" />
            <line x1="0" y1="0" x2="0" y2="6" stroke="var(--map-hatch)" strokeWidth="1.5" />
          </pattern>
        )}
      </defs>
      <rect width={W} height={H} fill="var(--map-sea)" />
      <g clipPath={`url(#${clip})`} stroke="var(--map-sea)" strokeWidth={focus === "europe" ? 0.6 : 0.25}>
        {PATHS[focus].map((p) => <path key={p.id} d={p.d} fill={fill(p.id)} />)}
      </g>
    </svg>
  );
}
