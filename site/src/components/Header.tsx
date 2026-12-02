import { REPO } from "../format";

interface Props {
  current: "roles" | "how";
  meta?: string;
}

export function Header({ current, meta }: Props) {
  return (
    <header className="bar">
      <a className="brand" href="#/">
        <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
          <circle cx="10" cy="10" r="8.25" fill="none" stroke="currentColor" strokeWidth="1.5" />
          <path d="M1.75 10h16.5M10 1.75c2.4 2.3 3.6 5 3.6 8.25S12.4 15.95 10 18.25M10 1.75C7.6 4.05 6.4 6.75 6.4 10s1.2 5.95 3.6 8.25" fill="none" stroke="currentColor" strokeWidth="1.2" />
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
