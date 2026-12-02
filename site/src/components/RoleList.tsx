import { useState } from "react";
import { RoleRow } from "./RoleRow";
import type { Role } from "../types";

interface Props {
  roles: Role[];
  isFresh: (r: Role) => boolean;
}

export function RoleList({ roles, isFresh }: Props) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <table className="roles">
      <thead>
        <tr><th scope="col">Role</th><th scope="col">Company</th><th scope="col">Where</th><th scope="col">Posted</th></tr>
      </thead>
      <tbody>
        {roles.map((r) => (
          <RoleRow key={r.key} role={r} fresh={isFresh(r)} open={open === r.key}
            onToggle={() => setOpen(open === r.key ? null : r.key)} />
        ))}
      </tbody>
    </table>
  );
}

/** Placeholder rows while jobs.json loads. */
export function SkeletonList() {
  return (
    <div className="skeleton" aria-busy="true" aria-label="Loading roles">
      {Array.from({ length: 8 }, (_, i) => <div key={i} className="skeleton-row" />)}
    </div>
  );
}
