import { DOTS, DOT_H, DOT_W } from "./dots";

interface Props {
  lit: Set<number>;
  title: string;
  className?: string;
}

/** The world as a field of dots; the dots of the area in view light up and fade as it changes. */
export function DotMap({ lit, title, className }: Props) {
  return (
    <svg className={className ? `dotmap ${className}` : "dotmap"} viewBox={`0 0 ${DOT_W} ${DOT_H}`}
      role="img" aria-label={title || undefined} aria-hidden={title ? undefined : true}>
      {DOTS.map(([x, y], i) => (
        <circle key={i} cx={x} cy={y} r={1.35} className={lit.has(i) ? "dot on" : "dot"}
          style={lit.has(i) ? { transitionDelay: `${(x / DOT_W) * 180}ms` } : undefined} />
      ))}
    </svg>
  );
}
