import { GROUPS } from "../roles";
import { EUROPE_IDS, mapFocus, shadedIds } from "../map/regions";
import { WorldMap } from "../map/WorldMap";
import type { GroupId } from "../types";

interface Props {
  counts: Record<GroupId, number>;
  on: GroupId[];
  onToggle: (g: GroupId) => void;
}

const SHADES = Object.fromEntries(GROUPS.map((g) => [g.id, shadedIds([g.id], [])])) as Record<GroupId, Set<string>>;

/** The map legend is the filter: one toggle per group, its area shaded on a small map. */
export function Legend({ counts, on, onToggle }: Props) {
  return (
    <div className="legend" role="group" aria-label="Where the role can be done from">
      {GROUPS.map((g) => {
        const pressed = on.includes(g.id);
        return (
          <button key={g.id} type="button" className="legend-entry" data-group={g.id} aria-pressed={pressed}
            onClick={() => onToggle(g.id)}>
            <span aria-hidden="true" className="legend-map">
              <WorldMap shaded={SHADES[g.id]} partial={g.id === "countries" ? EUROPE_IDS : undefined}
                hatched={g.id === "unclear"} focus={mapFocus([g.id])} title="" />
            </span>
            <span className="legend-name">{g.label}</span>
            <span className="legend-count">{(counts[g.id] ?? 0).toLocaleString("en-GB")}</span>
          </button>
        );
      })}
    </div>
  );
}
