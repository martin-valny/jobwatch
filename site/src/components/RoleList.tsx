import { useLayoutEffect, useRef } from "react";
import type { Role } from "../types";
import { prefersReducedMotion } from "../motion";
import { plural, shortDate, whereWords } from "../format";
import { GroupGlyph } from "./GroupGlyph";

interface Props {
  roles: Role[];
  isFresh: (r: Role) => boolean;
  selected: string | null;
  cursor: string | null;
  onOpen: (r: Role) => void;
}

export const rowId = (key: string) => `row-${key.replace(/[^a-zA-Z0-9_-]/g, "-")}`;

/** The column titles; the first also says how many roles are listed. */
export function ListHead({ count }: { count: number }) {
  return (
    <div className="cols">
      <span className="cols-title" aria-live="polite">{plural(count, "role")}</span>
      <span className="cols-company">Company</span>
      <span className="cols-where">Where</span>
      <span className="cols-date">Posted</span>
    </div>
  );
}

/** One line per role. The title is the button; the whole line answers the pointer. */
export function RoleList({ roles, isFresh, selected, cursor, onOpen }: Props) {
  // FLIP: after a filter change, roles that stay slide from where they were; roles that arrive fade in.
  const els = useRef(new Map<string, HTMLLIElement>());
  const before = useRef(new Map<string, number>());
  useLayoutEffect(() => {
    const now = new Map<string, number>();
    els.current.forEach((el, key) => now.set(key, el.getBoundingClientRect().top));
    if (!prefersReducedMotion() && before.current.size) {
      now.forEach((top, key) => {
        const el = els.current.get(key);
        if (!el || typeof el.animate !== "function") return;
        const was = before.current.get(key);
        if (was === undefined) el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 180, easing: "ease-out" });
        else if (Math.abs(was - top) > 1)
          el.animate([{ transform: `translateY(${was - top}px)` }, { transform: "none" }], { duration: 240, easing: "cubic-bezier(0.2, 0.8, 0.2, 1)" });
      });
    }
    before.current = now;
  });
  return (
    <ul className="rows">
      {roles.map((r) => (
        <li key={r.key} data-row ref={(el) => { if (el) els.current.set(r.key, el); else els.current.delete(r.key); }} className={[
          "row", r.key === selected ? "is-open" : "", r.key === cursor ? "is-cursor" : ""].join(" ").trim()}
        >
          <GroupGlyph group={r.groups[0] ?? "unclear"} className="row-glyph" />
          <span className="row-main">
            <button type="button" id={rowId(r.key)} className="row-title" aria-haspopup="dialog"
              aria-expanded={r.key === selected} onClick={() => onOpen(r)}>
              {r.title}
            </button>
            {isFresh(r) && <span className="new-dot" title="New"><span className="visually-hidden">New</span></span>}
            {r.student && <span className="tag">Student / intern</span>}
            {r.broad && <span className="tag tag-quiet">Broader match</span>}
          </span>
          <span className="row-meta">
            <span className="row-company">{r.company}</span>
            <span className="row-where" title={r.evidence || undefined}>{whereWords(r)}</span>
          </span>
          {r.evidence && <span className="row-evidence">{r.evidence}</span>}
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
