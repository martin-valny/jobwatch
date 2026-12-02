import type { ReactNode } from "react";

/** A plain message in the flow of the page: stale data, an empty selection, a failed load. "warn" is a bar across
 * the page; "error" is a box inside it. */
export function Notice({ children, tone = "info" }: { children: ReactNode; tone?: "info" | "warn" | "error" }) {
  return <div className={`notice notice-${tone}`} role={tone === "info" ? undefined : "status"}>{children}</div>;
}
