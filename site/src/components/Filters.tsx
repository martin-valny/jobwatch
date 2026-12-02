import { GROUPS } from "../roles";
import { useTween } from "../motion";
import { GroupGlyph } from "./GroupGlyph";
import type { GroupId } from "../types";

interface Props {
  counts: Record<GroupId, number>;
  on: GroupId[];
  onToggle: (g: GroupId) => void;
  onSolo: (g: GroupId) => void;
  onAll: () => void;
}

/** The sidebar: one line per group, its ring, its name, how many roles. Pressed lines are the groups shown. */
export function Filters({ counts, on, onToggle, onSolo, onAll }: Props) {
  return (
    <div className="side">
      <div className="side-group" role="group" aria-label="Where the role can be done from">
      <p className="side-title" aria-hidden="true">Where the role can be done from</p>
      {GROUPS.map((g) => (
        <button key={g.id} type="button" className={counts[g.id] ? "side-item" : "side-item is-empty"} data-group={g.id}
          aria-pressed={on.includes(g.id)} title="Shift-click to show only this group"
          onClick={(e) => (e.shiftKey || e.altKey ? onSolo(g.id) : onToggle(g.id))}>
          <GroupGlyph group={g.id} />
          <span className="side-label">{g.label}</span>
          <Count n={counts[g.id] ?? 0} />
        </button>
      ))}
      </div>
      {on.length < GROUPS.length && (
        <p className="side-note">
          {on.length} of {GROUPS.length} groups shown
          <button type="button" className="link-button" onClick={onAll}>Show all</button>
        </p>
      )}
    </div>
  );
}

function Count({ n }: { n: number }) {
  return <span className="side-count">{useTween(n).toLocaleString("en-GB")}</span>;
}
