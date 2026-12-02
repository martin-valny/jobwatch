import { memo } from "react";
import { DOTS, DOT_H, DOT_W, dotRegion } from "./dots";
import type { GroupId } from "../types";

interface Props {
  /** Each lit dot's group; dots not in the map stay unlit. */
  lit: Map<number, GroupId>;
  title: string;
  className?: string;
  /** When given, the map is a filter: a click on a region toggles its group. */
  onRegion?: (g: GroupId) => void;
}

/** The world as a field of dots; the dots of the area in view light up, sweeping west to east as it changes. */
export const DotMap = memo(function DotMap({ lit, title, className, onRegion }: Props) {
  return (
    <svg className={className ? `dotmap ${className}` : "dotmap"} viewBox={`0 0 ${DOT_W} ${DOT_H}`}
      role="img" aria-label={title || undefined} aria-hidden={title ? undefined : true}
      onClick={onRegion ? (e) => {
        const region = (e.target as Element).getAttribute("data-region") as GroupId | null;
        if (region) onRegion(region);
      } : undefined}>
      {DOTS.map(([x, y], i) => {
        const g = lit.get(i);
        return (
          <circle key={i} cx={x} cy={y} r={1.35} className={g ? `dot on d-${g}` : "dot"}
            data-region={onRegion ? dotRegion(i) : undefined}
            style={g ? { transitionDelay: `${Math.round((x / DOT_W) * 220)}ms` } : undefined} />
        );
      })}
    </svg>
  );
});
