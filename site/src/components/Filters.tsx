import { GROUPS } from "../roles";
import { useTween } from "../motion";
import type { GroupId } from "../types";

interface Props {
  counts: Record<GroupId, number>;
  on: GroupId[];
  onToggle: (g: GroupId) => void;
}

/** One pill per group: its dot, its name, how many roles. Pressed pills are the groups shown. */
export function Filters({ counts, on, onToggle }: Props) {
  return (
    <div className="pills" role="group" aria-label="Where the role can be done from">
      {GROUPS.map((g) => (
        <button key={g.id} type="button" className="pill" data-group={g.id} aria-pressed={on.includes(g.id)}
          onClick={() => onToggle(g.id)}>
          <span className={`gdot g-${g.id}`} aria-hidden="true" />
          <span>{g.label}</span>
          <Count n={counts[g.id] ?? 0} />
        </button>
      ))}
    </div>
  );
}

function Count({ n }: { n: number }) {
  return <span className="pill-count">{useTween(n).toLocaleString("en-GB")}</span>;
}
