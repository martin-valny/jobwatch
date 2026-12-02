import { memo } from "react";
import { DOTS, DOT_H, DOT_W, dotRegion } from "./dots";
import type { GroupId } from "../types";
import type { Lit } from "./dots";

interface Props {
  /** Each lit dot's group; dots not in the map stay unlit. */
  lit: Map<number, Lit | GroupId | number>;
  title: string;
  className?: string;
  /** When given, the map is a filter: a click on a region toggles its group. */
  onRegion?: (g: GroupId) => void;
  /** The region under the pointer (its dots are highlighted), and where to report it. */
  hover?: GroupId | null;
  onHover?: (g: GroupId | null) => void;
}

/** The world as a field of dots; the dots of the area in view light up, sweeping west to east as it changes. */
export const DotMap = memo(function DotMap({ lit, title, className, onRegion, hover, onHover }: Props) {
  return (
    <svg className={className ? `dotmap ${className}` : "dotmap"} viewBox={`0 0 ${DOT_W} ${DOT_H}`}
      role="img" aria-label={title || undefined} aria-hidden={title ? undefined : true}
      onMouseOver={onHover ? (e) => onHover((e.target as Element).getAttribute("data-region") as GroupId | null) : undefined}
      onMouseLeave={onHover ? () => onHover(null) : undefined}
      onClick={onRegion ? (e) => {
        const region = (e.target as Element).getAttribute("data-region") as GroupId | null;
        if (region) onRegion(region);
      } : undefined}>
      {DOTS.map(([x, y], i) => {
        const g = lit.get(i);
        const region = onRegion ? dotRegion(i) : undefined;
        const cls = (g ? `dot on d-${g}` : "dot") + (hover && region === hover ? " is-hover" : "");
        return (
          <circle key={i} cx={x} cy={y} r={1.35} className={cls}
            data-region={region}
            style={g ? { transitionDelay: `${Math.round((x / DOT_W) * 220)}ms` } : undefined} />
        );
      })}
    </svg>
  );
});
