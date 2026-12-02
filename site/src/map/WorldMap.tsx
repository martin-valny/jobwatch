import { useId } from "react";
import { geoEquirectangular, geoPath } from "d3-geo";
import { COUNTRIES } from "./regions";

const W = 360;
const H = 168;

// Projected once: every map on the page shares these paths and only changes which ones are shaded.
const projection = geoEquirectangular().fitExtent([[2, 2], [W - 2, H - 2]],
  { type: "FeatureCollection", features: COUNTRIES });
const toPath = geoPath(projection);
const PATHS = COUNTRIES.map((f) => ({ id: String(f.id), d: toPath(f) ?? "" }));

interface Props {
  shaded: Set<string>;
  /** Hatched instead of shaded: the region is not known. */
  hatched?: boolean;
  title: string;
  className?: string;
}

/** A small locator map: the world with the area a group or a role covers shaded. */
export function WorldMap({ shaded, hatched = false, title, className }: Props) {
  const pattern = useId();
  return (
    <svg className={className} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={title} preserveAspectRatio="xMidYMid meet">
      {hatched && (
        <defs>
          <pattern id={pattern} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="6" height="6" fill="var(--map-land)" />
            <line x1="0" y1="0" x2="0" y2="6" stroke="var(--map-hatch)" strokeWidth="1.5" />
          </pattern>
        </defs>
      )}
      <rect width={W} height={H} fill="var(--map-sea)" />
      {PATHS.map((p) => (
        <path key={p.id} d={p.d}
          fill={hatched ? `url(#${pattern})` : shaded.has(p.id) ? "var(--map-hit)" : "var(--map-land)"} />
      ))}
    </svg>
  );
}
