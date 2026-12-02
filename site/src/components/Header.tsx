import { REPO } from "../format";
import { useTheme } from "../theme";

interface Props {
  current: "roles" | "how";
  meta?: string;
}

export function Header({ current, meta }: Props) {
  const [theme, flip] = useTheme();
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
      <button type="button" className="icon-button theme-toggle" onClick={flip}
        aria-label={theme === "dark" ? "Switch to the light theme" : "Switch to the dark theme"}>
        {theme === "dark" ? (
          <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><circle cx="8" cy="8" r="3" fill="none" stroke="currentColor" strokeWidth="1.4" /><path d="M8 1.5v1.6M8 12.9v1.6M1.5 8h1.6M12.9 8h1.6M3.4 3.4l1.1 1.1M11.5 11.5l1.1 1.1M3.4 12.6l1.1-1.1M11.5 4.5l1.1-1.1" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" /></svg>
        ) : (
          <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M13.5 9.6A5.6 5.6 0 0 1 6.4 2.5a5.6 5.6 0 1 0 7.1 7.1Z" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" /></svg>
        )}
      </button>
    </header>
  );
}
