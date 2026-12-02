import { DOTS, DOT_H, DOT_W } from "./dots";
import type { GroupId } from "../types";

interface Props {
  /** Each lit dot's group (its colour); dots not in the map stay unlit. */
  lit: Map<number, GroupId>;
  title: string;
  className?: string;
}

/** The world as a field of dots; the dots of the area in view light up in their group's colour, sweeping west
 * to east as the filters change. */
export function DotMap({ lit, title, className }: Props) {
  return (
    <svg className={className ? `dotmap ${className}` : "dotmap"} viewBox={`0 0 ${DOT_W} ${DOT_H}`}
      role="img" aria-label={title || undefined} aria-hidden={title ? undefined : true}>
      {DOTS.map(([x, y], i) => {
        const g = lit.get(i);
        return (
          <circle key={i} cx={x} cy={y} r={1.35} className={g ? `dot on d-${g}` : "dot"}
            style={g ? { transitionDelay: `${Math.round((x / DOT_W) * 220)}ms` } : undefined} />
        );
      })}
    </svg>
  );
}
