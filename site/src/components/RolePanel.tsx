import { useEffect, useRef } from "react";
import { DotMap } from "../map/DotMap";
import { dotGroups } from "../map/dots";
import { shortDate, webUrl, whereWords } from "../format";
import type { Role } from "../types";

interface Props {
  role: Role;
  onClose: () => void;
}

/** The role, opened beside the list (full screen on a phone). */
export function RolePanel({ role, onClose }: Props) {
  const heading = useRef<HTMLHeadingElement>(null);
  const panel = useRef<HTMLElement>(null);
  useEffect(() => { heading.current?.focus(); }, [role.key]);
  // On a phone the panel covers the page: it is modal, the page behind is inert, and Tab stays inside.
  const sheet = typeof window.matchMedia === "function" && window.matchMedia("(max-width: 720px)").matches;
  useEffect(() => {
    if (!sheet) return;
    const behind = [...document.querySelectorAll("header.bar, main, footer")];
    behind.forEach((el) => el.setAttribute("inert", ""));
    return () => behind.forEach((el) => el.removeAttribute("inert"));
  }, [sheet]);
  const trap = (e: React.KeyboardEvent) => {
    if (!sheet || e.key !== "Tab" || !panel.current) return;
    const stops = [...panel.current.querySelectorAll<HTMLElement>("a[href], button")];
    const [first, last] = [stops[0], stops[stops.length - 1]];
    if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); }
    else if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last?.focus(); }
  };
  const where = whereWords(role);
  const text = role.summary || role.excerpt;
  const posted = shortDate(role.posted);
  const link = webUrl(role.url);
  return (
    <aside ref={panel} className="panel" role="dialog" aria-labelledby="panel-title" aria-modal={sheet || undefined}
      onKeyDown={trap}>
      <div className="panel-head">
        <span className={`gdot g-${role.groups[0] ?? "unclear"}`} aria-hidden="true" />
        <span className="panel-where">{where}</span>
        <button type="button" className="icon-button" onClick={onClose} aria-label="Close">
          <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" /></svg>
        </button>
      </div>
      <h2 id="panel-title" ref={heading} tabIndex={-1}>{role.title}</h2>
      <p className="panel-company">{role.company}</p>
      <DotMap className="panel-map" lit={dotGroups(role.groups, role.countries)} title={`Map: ${where}`} />
      {text && <p className="panel-text">{text}</p>}
      {role.evidence && (
        <div className="panel-evidence">
          <p className="label">Why {where}</p>
          <p>{role.evidence}</p>
        </div>
      )}
      <dl className="panel-facts">
        {posted && <><dt>Posted</dt><dd>{posted}</dd></>}
        <dt>Job board</dt><dd>{role.system}</dd>
      </dl>
      {link && (
        <a className="button-primary" href={link} target="_blank" rel="noopener noreferrer">
          Apply on {role.company}
          <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M5 11l6-6M6 5h5v5" stroke="currentColor" strokeWidth="1.5" fill="none" strokeLinecap="round" strokeLinejoin="round" /></svg>
        </a>
      )}
    </aside>
  );
}
