import { Roles } from "./pages/Roles";
import { loadSnapshot } from "./roles";

const load = () => loadSnapshot();

export function App() {
  return <Roles load={load} />;
}
