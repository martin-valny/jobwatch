/** The evidence with every quoted passage marked, so the deciding words stand out. `brief` keeps only the
 * quotes (or the listed places when there is no quote), for a row. */
export function Evidence({ text, brief = false, className = "evidence" }: { text: string; brief?: boolean; className?: string }) {
  const parts = text.split(/(“[^”]+”)/g).filter(Boolean);
  const quotes = parts.filter((p) => p.startsWith("“"));
  const shown = brief && quotes.length ? quotes : brief ? [text.replace(/^Listed as:\s*/, "")] : parts;
  return (
    <span className={className}>
      {shown.map((p, i) => (p.startsWith("“") ? <q key={i}><mark>{p.slice(1, -1)}</mark></q> : <span key={i}>{p}</span>))}
    </span>
  );
}
