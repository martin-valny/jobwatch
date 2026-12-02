import type { ReactNode } from "react";

/** A plain message in the flow of the page: stale data, an empty selection, a failed load. */
export function Notice({ children, tone = "info" }: { children: ReactNode; tone?: "info" | "warn" }) {
  return <div className={`notice notice-${tone}`} role={tone === "warn" ? "status" : undefined}>{children}</div>;
}
