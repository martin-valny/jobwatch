import { mapFocus, shadedIds } from "../map/regions";
import { WorldMap } from "../map/WorldMap";
import { shortDate, webUrl, whereWords } from "../format";
import type { Role } from "../types";

interface Props {
  role: Role;
  fresh: boolean;
  open: boolean;
  onToggle: () => void;
}

export function RoleRow({ role, fresh, open, onToggle }: Props) {
  const where = whereWords(role);
  const detailId = `role-${role.key.replace(/[^a-zA-Z0-9_-]/g, "-")}`;
  const text = role.summary || role.excerpt;
  const posted = shortDate(role.posted);
  const link = webUrl(role.url);
  return (
    <>
      <tr className={open ? "row open" : "row"}>
        <td className="c-title">
          <button type="button" className="row-toggle" aria-expanded={open} aria-controls={detailId} onClick={onToggle}>
            <span className="title">{role.title}</span>
          </button>
          {fresh && <span className="tag tag-new">New</span>}
          {role.student && <span className="tag">Student / intern</span>}
          {role.broad && <span className="tag tag-quiet">Broader match</span>}
        </td>
        <td className="c-company">{role.company}</td>
        <td className="c-where"><span className="swatch" aria-hidden="true" />{where}</td>
        <td className="c-date">{posted}</td>
      </tr>
      {open && (
        <tr className="detail" id={detailId}>
          <td colSpan={4}>
            <div className="detail-grid">
              <WorldMap className="detail-map" shaded={shadedIds(role.groups, role.countries)}
                hatched={role.groups.length === 1 && role.groups[0] === "unclear"} focus={mapFocus(role.groups)}
                title={`Map: ${where}`} />
              <div className="detail-body">
                {text && <p className="detail-text">{text}</p>}
                {role.evidence && <p className="evidence"><span className="evidence-label">Placed as {where}: </span>{role.evidence}</p>}
                <p className="detail-meta">
                  {[posted && `Posted ${posted}`, `on ${role.system}`].filter(Boolean).join(" ")}
                </p>
                {link && (
                  <a className="apply" href={link} target="_blank" rel="noopener noreferrer">
                    Apply on {role.company} <span aria-hidden="true">↗</span>
                  </a>
                )}
              </div>
            </div>
          </td>
        </tr>
      )}
    </>
  );
}
