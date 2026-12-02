import { useEffect, useMemo, useRef } from "react";
import { DotMap } from "../map/DotMap";
import { dotGroups } from "../map/dots";
import { shortDate, webUrl, whereWords } from "../format";
import { GroupGlyph } from "./GroupGlyph";
import type { Role } from "../types";

interface Props {
  role: Role;
  onClose: () => void;
}

const SHOUTED = /^ABOUT\s+(?:[A-Z0-9&.'’-]+\s+)*(?=[A-Z][a-z])/;
const HEADER = /^(?:job description\s*:?|(?:position summary|job summary|role overview|about (?:the )?(?:role|company|team|position|us)|overview|summary|the role)\s*:)\s*/i;

/** A posting's opening headers are not news: "ABOUT PROXIMA …", "Position Summary: Job Description …". */
export function trimBoilerplate(text: string): string {
  let out = text.trim();
  for (let i = 0; i < 4; i++) {
    const next = out.replace(SHOUTED, "").replace(HEADER, "");
    if (next === out) break;
    out = next;
  }
  return out;
}

/** The evidence split by where it came from: the location field, the application form, the posting's words. */
export function parseEvidence(text: string): { location: string; form: string; quotes: string[] } {
  const quotes = [...text.matchAll(/“([^”]+)”/g)].map((m) => m[1]);
  const bare = text.replace(/;?\s*the posting says:.*$/s, "").replace(/“[^”]*”/g, "").trim();
  const [loc, form = ""] = bare.split(/;?\s*application form:\s*/i);
  return { location: loc.replace(/^Listed as:\s*/i, "").trim(), form: form.trim(), quotes };
}

function Sources({ text }: { text: string }) {
  const { location, form, quotes } = parseEvidence(text);
  return (
    <dl className="sources">
      {location && <><dt>From the location field</dt><dd>{location}</dd></>}
      {form && <><dt>From the application form</dt><dd>{form}</dd></>}
      {quotes.length > 0 && <><dt>From the posting</dt><dd>{quotes.map((q, i) => <q key={i}><mark>{q}</mark></q>)}</dd></>}
    </dl>
  );
}

/** The role, opened beside the list (full screen on a phone): where it can be done from and why, first. */
export function RolePanel({ role, onClose }: Props) {
  const heading = useRef<HTMLHeadingElement>(null);
  const panel = useRef<HTMLElement>(null);
  useEffect(() => { heading.current?.focus(); }, [role.key]);
  // On a phone the panel covers the page: it is modal, the page behind is inert, and Tab stays inside.
  const sheet = typeof window.matchMedia === "function" && window.matchMedia("(max-width: 720px)").matches;
  useEffect(() => {
    if (!sheet) return;
    const behind = [...document.querySelectorAll("header.bar, .side, main, footer")];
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
  const text = trimBoilerplate(role.summary || role.excerpt);
  const posted = shortDate(role.posted);
  const link = webUrl(role.url);
  const lit = useMemo(() => dotGroups(role.groups, role.countries), [role.groups, role.countries]);
  return (
    <aside ref={panel} className="panel" role="dialog" aria-labelledby="panel-title" aria-modal={sheet || undefined}
      onKeyDown={trap}>
      <div className="panel-head">
        <span className="panel-company">{role.company}</span>
        <button type="button" className="icon-button" onClick={onClose} aria-label="Close">
          <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" /></svg>
        </button>
      </div>
      <h2 id="panel-title" ref={heading} tabIndex={-1}>{role.title}</h2>
      <section className="verdict" aria-label="Where it can be done from">
        <p className="verdict-line"><GroupGlyph group={role.groups[0] ?? "unclear"} />{where}</p>
        {role.evidence && <Sources text={role.evidence} />}
      </section>
      <DotMap className="panel-map" lit={lit} title={`Map: ${where}`} />
      {text && <p className="panel-text">{text}</p>}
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
