export type GroupId = "worldwide" | "europe" | "countries" | "us" | "elsewhere" | "unclear";

/** One role, as `python jobwatch.py run --json` writes it. */
export interface Role {
  key: string;
  title: string;
  company: string;
  url: string;
  system: string;
  posted: string;
  first_seen: string;
  locations: string[];
  groups: GroupId[];
  countries: string[];
  evidence: string;
  summary: string;
  excerpt: string;
  broad: boolean;
  student: boolean;
  /** The board it was read from, and the last day it was seen there. */
  board?: string;
  seen?: string;
}

export interface Snapshot {
  generated: string;
  boards_read: number;
  counts: Record<GroupId, number>;
  roles: Role[];
}
