import type { SortKey } from "../roles";

interface Props {
  sort: SortKey;
  onSort: (k: SortKey) => void;
  query: string;
  onQuery: (q: string) => void;
  newOnly: boolean;
  onNewOnly: (v: boolean) => void;
  newCount: number;
  showBroad: boolean;
  onShowBroad: (v: boolean) => void;
}

/** Search, New, Broader matches: one row, one control style. */
export function Toolbar({ sort, onSort, query, onQuery, newOnly, onNewOnly, newCount, showBroad, onShowBroad }: Props) {
  return (
    <div className="toolbar">
      <label className="search">
        <span className="visually-hidden">Search titles and companies</span>
        <svg className="search-icon" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><circle cx="7" cy="7" r="4.5" fill="none" stroke="currentColor" strokeWidth="1.4" /><path d="M10.5 10.5L14 14" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" /></svg>
        <input type="search" value={query} placeholder="Search titles and companies"
          onChange={(e) => onQuery(e.target.value)} />
        <kbd className="kbd" aria-hidden="true">/</kbd>
      </label>
      <button type="button" className="toggle" aria-pressed={newOnly} disabled={newCount === 0 && !newOnly}
        onClick={() => onNewOnly(!newOnly)}
        title={newCount === 0 ? "Nothing new since your last visit" : undefined}>
        New<span>{newCount.toLocaleString("en-GB")}</span>
      </button>
      <label className="toggle sort">
        <span className="sort-label">Sort</span>
        <select value={sort} onChange={(e) => onSort(e.target.value as SortKey)} aria-label="Sort roles">
          <option value="new">New first</option>
          <option value="where">Most open first</option>
          <option value="company">Company A–Z</option>
        </select>
      </label>
      <button type="button" className="toggle" aria-pressed={showBroad} onClick={() => onShowBroad(!showBroad)}
        title="Titles that only a looser filter accepts; less relevant">
        Broader matches
      </button>
    </div>
  );
}
