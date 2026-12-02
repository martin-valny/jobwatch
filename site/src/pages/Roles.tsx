import { useEffect, useMemo, useState } from "react";
import { Header } from "../components/Header";
import { Legend } from "../components/Legend";
import { Notice } from "../components/Notice";
import { RoleList, SkeletonList } from "../components/RoleList";
import { Toolbar } from "../components/Toolbar";
import { longDate, plural, REPO, stamp } from "../format";
import { countByGroup, filterRoles, GROUPS, isNew, isStale } from "../roles";
import { readPrefs, writePrefs, type Prefs } from "../storage";
import type { GroupId, Snapshot } from "../types";

interface Props {
  load: () => Promise<Snapshot>;
  now?: Date;
}

const SEEN_AFTER_MS = 10_000;

export function Roles({ load, now = new Date() }: Props) {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [failed, setFailed] = useState(false);
  const [initial] = useState(readPrefs);            // lastVisit as it was when the page opened
  const [prefs, setPrefs] = useState<Prefs>(initial);
  const [query, setQuery] = useState("");

  useEffect(() => {
    let live = true;
    load().then((s) => live && setSnap(s), () => live && setFailed(true));
    return () => { live = false; };
  }, [load]);

  // Filters are saved as they change; the visit date is kept as last stored (see below), never rolled back.
  useEffect(() => { writePrefs({ ...prefs, lastVisit: readPrefs().lastVisit }); }, [prefs]);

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
    () => filterRoles(visible, { groups: prefs.groups, query, newOnly: prefs.newOnly, showBroad: prefs.showBroad }, lastVisit, now),
    [visible, prefs, query, lastVisit, now]);
  const newCount = useMemo(() => visible.filter((r) => isNew(r, lastVisit, now)).length, [visible, lastVisit, now]);

  if (failed) {
    return (
      <>
        <Header current="roles" />
        <main className="page">
          <Notice tone="warn">
            <p>The role list could not be loaded.</p>
            <p>Try again in a minute, or read the <a href={REPO}>source code and the daily reports on GitHub</a>.</p>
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
      <Header current="roles" meta={`Updated ${stamp(snap.generated)} · ${plural(snap.boards_read, "job board")} read`} />
      {isStale(snap.generated, now) && (
        <Notice tone="warn">
          This list was last updated on {longDate(snap.generated)}. The daily run may have failed; roles may have
          closed since.
        </Notice>
      )}
      <main className="page">
        <h1>Remote roles in computational biology</h1>
        <p className="lede">
          {plural(snap.roles.filter((r) => !r.broad).length, "role")} found today across {plural(snap.boards_read, "job board")}.
          Pick where you can work from; every role shows the words in the posting that decide it.
        </p>
        <Legend counts={countByGroup(visible)} on={prefs.groups} onToggle={toggle} />
        <Toolbar query={query} onQuery={setQuery} newOnly={prefs.newOnly} onNewOnly={(v) => update({ newOnly: v })}
          newCount={newCount} total={visible.length} />
        <p className="count" aria-live="polite">
          {plural(shown.length, "role")}{shown.length > 1 ? " · new first, then most recently posted" : ""}
        </p>
        {shown.length > 0 ? (
          <RoleList roles={shown} isFresh={(r) => isNew(r, lastVisit, now)} />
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
        <label className="broad">
          <input type="checkbox" checked={prefs.showBroad} onChange={(e) => update({ showBroad: e.target.checked })} />
          Show broader matches (looser title filter, less relevant)
        </label>
      </main>
      <footer className="foot">
        <p>Data from {longDate(snap.generated)}. jobwatch reads public job boards once a day; it never applies for you.</p>
        <p><a href={REPO}>Source code on GitHub</a></p>
      </footer>
    </>
  );
}
