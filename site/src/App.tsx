import { useEffect, useState } from "react";
import { HowItWorks } from "./pages/HowItWorks";
import { Roles } from "./pages/Roles";
import { loadSnapshot } from "./roles";

const load = () => loadSnapshot();

/** Hash routes, so a reload works on GitHub Pages without server rewrites: #/ and #/how-it-works. */
function route(): "roles" | "how" {
  return window.location.hash.startsWith("#/how-it-works") ? "how" : "roles";
}

export function App() {
  const [page, setPage] = useState(route);
  useEffect(() => {
    const onHash = () => { setPage(route()); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  useEffect(() => {
    document.title = page === "how" ? "How it works · jobwatch" : "jobwatch · remote roles in computational biology";
  }, [page]);
  return page === "how" ? <HowItWorks load={load} /> : <Roles load={load} />;
}
