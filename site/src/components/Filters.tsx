import { GROUPS } from "../roles";
import { useTween } from "../motion";
import { GroupGlyph } from "./GroupGlyph";
import type { GroupId } from "../types";

interface Props {
  counts: Record<GroupId, number>;
  on: GroupId[];
  onToggle: (g: GroupId) => void;
}

/** The sidebar: one line per group, its ring, its name, how many roles. Pressed lines are the groups shown. */
export function Filters({ counts, on, onToggle }: Props) {
  return (
    <div className="side" role="group" aria-label="Where the role can be done from">
      <p className="side-title" aria-hidden="true">Where the role can be done from</p>
      {GROUPS.map((g) => (
        <button key={g.id} type="button" className={counts[g.id] ? "side-item" : "side-item is-empty"} data-group={g.id}
          aria-pressed={on.includes(g.id)} onClick={() => onToggle(g.id)}>
          <GroupGlyph group={g.id} />
          <span className="side-label">{g.label}</span>
          <Count n={counts[g.id] ?? 0} />
        </button>
      ))}
    </div>
  );
}

function Count({ n }: { n: number }) {
  return <span className="side-count">{useTween(n).toLocaleString("en-GB")}</span>;
}
