import { REPO } from "../format";

interface Props {
  current: "roles" | "how";
  meta?: string;
}

export function Header({ current, meta }: Props) {
  return (
    <header className="bar">
      <a className="brand" href="#/">
        <svg viewBox="0 0 14 14" width="16" height="16" aria-hidden="true">
          <circle cx="7" cy="7" r="6" fill="none" stroke="currentColor" strokeWidth="1.25" />
          <circle cx="7" cy="7" r="3" fill="none" stroke="currentColor" strokeWidth="1.25" />
          <circle cx="7" cy="7" r="0.9" fill="currentColor" />
        </svg>
        jobwatch
      </a>
      <nav aria-label="Main">
        <a href="#/" aria-current={current === "roles" ? "page" : undefined}>Roles</a>
        <a href="#/how-it-works" aria-current={current === "how" ? "page" : undefined}>How it works</a>
        <a href={REPO}>GitHub</a>
      </nav>
      {meta && <p className="bar-meta">{meta}</p>}
    </header>
  );
}
