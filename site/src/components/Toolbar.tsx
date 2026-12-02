interface Props {
  query: string;
  onQuery: (q: string) => void;
  newOnly: boolean;
  onNewOnly: (v: boolean) => void;
  newCount: number;
  total: number;
}

export function Toolbar({ query, onQuery, newOnly, onNewOnly, newCount, total }: Props) {
  return (
    <div className="toolbar">
      <label className="search">
        <span className="visually-hidden">Search titles and companies</span>
        <input type="search" value={query} placeholder="Search titles and companies"
          onChange={(e) => onQuery(e.target.value)} />
        <kbd className="kbd" aria-hidden="true">/</kbd>
      </label>
      <div className="segmented" role="group" aria-label="Which roles">
        <button type="button" aria-pressed={!newOnly} onClick={() => onNewOnly(false)}>All · {total.toLocaleString("en-GB")}</button>
        <button type="button" aria-pressed={newOnly} onClick={() => onNewOnly(true)}>New · {newCount.toLocaleString("en-GB")}</button>
      </div>
    </div>
  );
}
