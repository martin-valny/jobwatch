import { useEffect, useMemo, useState } from "react";
import { flushSync } from "react-dom";
import { prefersReducedMotion } from "../motion";
import { Filters } from "../components/Filters";
import { Header } from "../components/Header";
import { Notice } from "../components/Notice";
import { ListHead, RoleList, rowId, SkeletonList } from "../components/RoleList";
import { RolePanel } from "../components/RolePanel";
import { Toolbar } from "../components/Toolbar";
import { longDate, REPO, stamp } from "../format";
import { countByGroup, filterRoles, filtersFromHash, filtersToHash, GROUPS, isNew, isStale, sortRoles, type SortKey } from "../roles";
import { readPrefs, writePrefs, type Prefs } from "../storage";
import type { GroupId, Role, Snapshot } from "../types";

interface Props {
  load: () => Promise<Snapshot>;
  now?: Date;
}

const SEEN_AFTER_MS = 10_000;
const SORTED: Record<SortKey, string> = {
  new: "new first, then most recently posted",
  where: "most widely open first",
  company: "by company, A to Z",
};

export function Roles({ load, now: nowProp }: Props) {
  const [now] = useState(() => nowProp ?? new Date());
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [initial] = useState(readPrefs);            // lastVisit as it was when the page opened
  // A link's filters win over the remembered ones, so a shared view opens as it was shared.
  const [prefs, setPrefs] = useState<Prefs>(() => ({ ...initial, ...(filtersFromHash(window.location.hash) ?? {}) }));
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<SortKey>("new");
  const [selected, setSelected] = useState<string | null>(null);
  const [cursor, setCursor] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    load().then((s) => live && setSnap(s), () => live && setFailed(true));
    return () => { live = false; };
  }, [load, attempt]);

  // Filters are saved as they change; the visit date is kept as last stored (see below), never rolled back.
  useEffect(() => {
    writePrefs({ ...prefs, lastVisit: readPrefs().lastVisit });
    const hash = filtersToHash(prefs.groups, prefs.newOnly, prefs.showBroad);
    if (window.location.hash !== hash) window.history.replaceState(null, "", hash);
  }, [prefs]);

  // After a short look, this list counts as seen. The day stored is the day of the data, not the visitor's
  // clock: a visit before the morning run has not seen that day's roles yet.
  useEffect(() => {
    if (!snap) return;
    const seenDay = snap.generated.slice(0, 10);
    const mark = () => writePrefs({ ...readPrefs(), lastVisit: seenDay });
    const t = window.setTimeout(mark, SEEN_AFTER_MS);
    window.addEventListener("pagehide", mark);
    return () => { window.clearTimeout(t); window.removeEventListener("pagehide", mark); };
  }, [snap]);

  const lastVisit = initial.lastVisit;
  const update = (p: Partial<Prefs>) => setPrefs((old) => ({ ...old, ...p }));
  const toggle = (g: GroupId) =>
    update({ groups: prefs.groups.includes(g) ? prefs.groups.filter((x) => x !== g) : [...prefs.groups, g] });

  const visible = useMemo(() => (snap ? snap.roles.filter((r) => prefs.showBroad || !r.broad) : []), [snap, prefs.showBroad]);
  const shown = useMemo(
    () => sortRoles(filterRoles(visible, { groups: prefs.groups, query, newOnly: prefs.newOnly, showBroad: prefs.showBroad }, lastVisit, now), sort),
    [visible, prefs, query, lastVisit, now, sort]);
  // Counts tell the truth about what is shown: chips count the roles the search and New keep (whatever the
  // groups), All and New count what the groups and the search keep.
  const base = { query, showBroad: prefs.showBroad };
  const chipCounts = useMemo(() => countByGroup(filterRoles(visible,
    { ...base, groups: GROUPS.map((g) => g.id), newOnly: prefs.newOnly }, lastVisit, now)),
    [visible, query, prefs.newOnly, prefs.showBroad, lastVisit, now]);  // eslint-disable-line react-hooks/exhaustive-deps
  const inGroups = useMemo(() => filterRoles(visible, { ...base, groups: prefs.groups, newOnly: false }, lastVisit, now),
    [visible, query, prefs.groups, prefs.showBroad, lastVisit, now]);  // eslint-disable-line react-hooks/exhaustive-deps
  const newCount = useMemo(() => inGroups.filter((r) => isNew(r, lastVisit, now)).length, [inGroups, lastVisit, now]);
  const open = shown.find((r) => r.key === selected) ?? null;

  // A role filtered away takes its panel (and the keyboard cursor) with it.
  useEffect(() => { if (selected && !open) setSelected(null); }, [selected, open]);
  useEffect(() => { if (cursor && !shown.some((r) => r.key === cursor)) setCursor(null); }, [cursor, shown]);

  // Opening or closing a role: where the browser can, its title glides between the row and the panel (a view
  // transition). The name is set only for the transition, so it works on every open, not just the first.
  type VT = { finished: Promise<void> };
  const glide = (from: HTMLElement | null, update: () => void, to: () => HTMLElement | null) => {
    const start = (document as Document & { startViewTransition?: (cb: () => void) => VT }).startViewTransition;
    if (!start || !from || prefersReducedMotion()) { update(); return; }
    from.style.setProperty("view-transition-name", "role-title");
    let target: HTMLElement | null = null;
    const vt = start.call(document, () => {
      from.style.removeProperty("view-transition-name");
      flushSync(update);
      target = to();
      target?.style.setProperty("view-transition-name", "role-title");
    });
    vt.finished.finally(() => target?.style.removeProperty("view-transition-name"));
  };
  const openRole = (key: string | null) => {
    if (!key) { setSelected(null); return; }
    glide(document.getElementById(rowId(key)), () => setSelected(key), () => document.getElementById("panel-title"));
  };

  const close = () => {
    const key = selected;
    glide(document.getElementById("panel-title"), () => setSelected(null), () => (key ? document.getElementById(rowId(key)) : null));
    if (key) document.getElementById(rowId(key))?.focus();          // back to the role it came from
  };
  // Keyboard, as in Linear: / search, j/k or arrows move, Enter opens, Esc closes. Typing in a field is left alone.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const typing = e.target instanceof HTMLElement && e.target.closest("input, textarea, select");
      if (e.key === "Escape") {
        if (open) close();
        else if (typing) (e.target as HTMLElement).blur();
        return;
      }
      if (typing) return;
      if (e.key === "/") {
        e.preventDefault();
        document.querySelector<HTMLInputElement>(".search input")?.focus();
        return;
      }
      const step = e.key === "j" || e.key === "ArrowDown" ? 1 : e.key === "k" || e.key === "ArrowUp" ? -1 : 0;
      if (step && shown.length) {
        e.preventDefault();
        const at = shown.findIndex((r) => r.key === (open ? selected : cursor));
        const next = shown[at < 0 ? (step > 0 ? 0 : shown.length - 1) : Math.max(0, Math.min(shown.length - 1, at + step))];
        setCursor(next.key);
        if (open) setSelected(next.key);
        document.getElementById(rowId(next.key))?.scrollIntoView?.({ block: "nearest" });
      } else if (e.key === "Enter" && cursor && !open
        && (document.activeElement === document.body || document.activeElement?.id === rowId(cursor))) {
        e.preventDefault();
        setSelected(cursor);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (failed) {
    return (
      <>
        <Header current="roles" />
        <main className="page">
          <Notice tone="error">
            <p>The role list could not be loaded.</p>
            <p>Try again in a minute, or read the <a href={REPO}>source code and the daily reports on GitHub</a>.</p>
            <button type="button" className="toggle" onClick={() => { setFailed(false); setAttempt((n) => n + 1); }}>Try again</button>
          </Notice>
        </main>
      </>
    );
  }

  if (!snap) {
    return (
      <>
        <Header current="roles" />
        <main className="page"><SkeletonList /></main>
      </>
    );
  }

  const groupsOff = prefs.groups.length === 0;
  return (
    <>
      <Header current="roles" meta={`Updated ${stamp(snap.generated)}`} />
      {isStale(snap.generated, now) && (
        <Notice tone="warn">
          This list was last updated on {longDate(snap.generated)}. The daily run may have failed; roles may have
          closed since.
        </Notice>
      )}
      <div className={open ? "app has-panel" : "app"}>
        <Filters counts={chipCounts} on={prefs.groups} onToggle={toggle} onSolo={(g) => update({ groups: [g] })} onAll={() => update({ groups: GROUPS.map((g) => g.id) })} />
        <main className="list">
          <h1 className="visually-hidden">Remote roles in computational biology</h1>
          <Toolbar sort={sort} onSort={setSort} query={query} onQuery={setQuery} newOnly={prefs.newOnly} onNewOnly={(v) => update({ newOnly: v })}
            newCount={newCount} showBroad={prefs.showBroad} onShowBroad={(v) => update({ showBroad: v })} />
          <p className="intro">
            {snap.boards_read.toLocaleString("en-GB")} boards read · {SORTED[sort]} · <a href="#/how-it-works">How it works</a>
            <span className="intro-updated"> · Updated {stamp(snap.generated)}</span>
          </p>
          <ListHead count={shown.length} />
          {shown.length > 0 ? (
            <RoleList roles={shown}
              isFresh={(r: Role) => isNew(r, lastVisit, now)} selected={selected} cursor={cursor}
              onOpen={(r) => { setCursor(r.key); openRole(r.key === selected ? null : r.key); }} />
          ) : groupsOff ? (
            <Notice>
              <p>No roles match: every group is switched off.</p>
              <button type="button" className="link-button" onClick={() => update({ groups: GROUPS.map((g) => g.id) })}>Show all groups</button>
            </Notice>
          ) : (
            <Notice>
              <p>No roles match {query ? `“${query}” in the groups switched on` : "the groups switched on"}{prefs.newOnly ? " among the new ones" : ""}.</p>
              <button type="button" className="link-button"
                onClick={() => { setQuery(""); update({ newOnly: false, groups: GROUPS.map((g) => g.id) }); }}>Show every role</button>
            </Notice>
          )}
        </main>
        {open && <RolePanel role={open} onClose={close} />}
      </div>
      <footer className="foot">
        <p>jobwatch reads public job boards once a day and links to each posting; it never applies for you.</p>
        <p className="shortcuts"><kbd>/</kbd> search <kbd>j</kbd><kbd>k</kbd> move <kbd>Enter</kbd> open <kbd>Esc</kbd> close</p>
        <p><a href={REPO}>Source code on GitHub</a></p>
      </footer>
    </>
  );
}
