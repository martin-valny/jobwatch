import { GROUPS } from "../roles";
import { useTween } from "../motion";
import { GroupGlyph } from "./GroupGlyph";
import type { GroupId } from "../types";

interface Props {
  counts: Record<GroupId, number>;
  on: GroupId[];
  onToggle: (g: GroupId) => void;
}

/** One chip per group: its symbol, its name, how many roles. Pressed chips are the groups shown. */
export function Filters({ counts, on, onToggle }: Props) {
  return (
    <div className="chips" role="group" aria-label="Where the role can be done from">
      {GROUPS.map((g) => (
        <button key={g.id} type="button" className={counts[g.id] ? "chip" : "chip is-empty"} data-group={g.id}
          aria-pressed={on.includes(g.id)} onClick={() => onToggle(g.id)}>
          <GroupGlyph group={g.id} />
          <span>{g.label}</span>
          <Count n={counts[g.id] ?? 0} />
        </button>
      ))}
    </div>
  );
}

function Count({ n }: { n: number }) {
  return <span className="chip-count">{useTween(n).toLocaleString("en-GB")}</span>;
}
