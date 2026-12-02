import type { Role } from "../types";
import { shortDate, whereWords } from "../format";
import { GroupGlyph } from "./GroupGlyph";

interface Props {
  roles: Role[];
  isFresh: (r: Role) => boolean;
  selected: string | null;
  cursor: string | null;
  onOpen: (r: Role) => void;
}

export const rowId = (key: string) => `row-${key.replace(/[^a-zA-Z0-9_-]/g, "-")}`;

/** One line per role. The title is the button; the whole line answers the pointer. */
export function RoleList({ roles, isFresh, selected, cursor, onOpen }: Props) {
  return (
    <ul className="rows">
      {roles.map((r) => (
        <li key={r.key} data-row className={[
          "row", r.key === selected ? "is-open" : "", r.key === cursor ? "is-cursor" : ""].join(" ").trim()}
        >
          <GroupGlyph group={r.groups[0] ?? "unclear"} className="row-glyph" />
          <span className="row-main">
            <button type="button" id={rowId(r.key)} className="row-title" aria-haspopup="dialog"
              aria-expanded={r.key === selected} onClick={() => onOpen(r)}>
              {r.title}
            </button>
            {isFresh(r) && <span className="tag tag-new">New</span>}
            {r.student && <span className="tag">Student / intern</span>}
            {r.broad && <span className="tag tag-quiet">Broader match</span>}
          </span>
          <span className="row-meta">
            <span className="row-company">{r.company}</span>
            <span className="row-where">{whereWords(r)}</span>
          </span>
          <span className="row-date">{shortDate(r.posted)}</span>
        </li>
      ))}
    </ul>
  );
}

/** Placeholder lines while jobs.json loads. */
export function SkeletonList() {
  return (
    <div className="skeleton" aria-busy="true" aria-label="Loading roles">
      {Array.from({ length: 8 }, (_, i) => <div key={i} className="skeleton-row" />)}
    </div>
  );
}
