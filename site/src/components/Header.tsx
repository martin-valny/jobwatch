import { REPO } from "../format";

interface Props {
  current: "roles" | "how";
  meta?: string;
}

export function Header({ current, meta }: Props) {
  return (
    <header className="bar">
      <a className="brand" href="#/">jobwatch</a>
      <nav aria-label="Main">
        <a href="#/" aria-current={current === "roles" ? "page" : undefined}>Roles</a>
        <a href="#/how-it-works" aria-current={current === "how" ? "page" : undefined}>How it works</a>
        <a href={REPO}>GitHub</a>
      </nav>
      {meta && <p className="bar-meta">{meta}</p>}
    </header>
  );
}
