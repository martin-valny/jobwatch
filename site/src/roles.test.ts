import { afterEach, describe, expect, it, vi } from "vitest";
import { filterRoles, loadSnapshot, isNew, isStale, type Filters } from "./roles";
import type { Role } from "./types";

function role(over: Partial<Role>): Role {
  return {
    key: over.title ?? "k", title: "Computational Biologist", company: "Synthetic Bio", url: "https://example.org/1",
    system: "Ashby", posted: "2026-11-30", first_seen: "2026-12-01", locations: ["Remote"], groups: ["europe"],
    countries: [], evidence: "Listed as: Remote", summary: "", excerpt: "", broad: false, student: false, ...over,
  };
}

const ALL_ON: Filters = { groups: ["worldwide", "europe", "countries", "us", "elsewhere", "unclear"], query: "",
  newOnly: false, showBroad: false };
const today = new Date("2026-12-08T09:00:00Z");

describe("filterRoles", () => {
  it("shows a role in two groups when either is on", () => {
    const r = role({ title: "Both", groups: ["europe", "us"] });
    expect(filterRoles([r], { ...ALL_ON, groups: ["us"] }, null, today)).toEqual([r]);
    expect(filterRoles([r], { ...ALL_ON, groups: ["worldwide"] }, null, today)).toEqual([]);
  });

  it("searches titles and companies, ignoring case", () => {
    const a = role({ title: "Bioinformatics Scientist", company: "Natera" });
    const b = role({ title: "Data Engineer", company: "Acme" });
    expect(filterRoles([a, b], { ...ALL_ON, query: "BIOINF" }, null, today)).toEqual([a]);
    expect(filterRoles([a, b], { ...ALL_ON, query: "acme" }, null, today)).toEqual([b]);
  });

  it("hides broader matches unless asked", () => {
    const r = role({ broad: true });
    expect(filterRoles([r], ALL_ON, null, today)).toEqual([]);
    expect(filterRoles([r], { ...ALL_ON, showBroad: true }, null, today)).toEqual([r]);
  });

  it("puts new roles first, then the most recently posted", () => {
    const old = role({ title: "Old", first_seen: "2026-11-01", posted: "2026-12-05" });
    const fresh = role({ title: "Fresh", first_seen: "2026-12-07", posted: "2026-11-01" });
    const freshLater = role({ title: "Fresh later", first_seen: "2026-12-07", posted: "2026-12-06" });
    expect(filterRoles([old, fresh, freshLater], ALL_ON, "2026-12-05", today).map((r) => r.title))
      .toEqual(["Fresh later", "Fresh", "Old"]);
  });
});

describe("isNew", () => {
  it("means first seen after the last visit", () => {
    expect(isNew(role({ first_seen: "2026-12-02" }), "2026-12-01", today)).toBe(true);
    expect(isNew(role({ first_seen: "2026-11-30" }), "2026-12-01", today)).toBe(false);
  });

  it("means posted in the last 7 days on a first visit", () => {
    // Critique: on a first visit every role was "new", May internships included.
    expect(isNew(role({ first_seen: "2026-12-08", posted: "2026-12-02" }), null, today)).toBe(true);
    expect(isNew(role({ first_seen: "2026-12-08", posted: "2026-05-13" }), null, today)).toBe(false);
    expect(isNew(role({ first_seen: "2026-12-01", posted: "" }), null, today)).toBe(true);     // no date: first seen
    expect(isNew(role({ first_seen: "2026-11-30", posted: "" }), null, today)).toBe(false);
  });

  it("drives the New filter", () => {
    const a = role({ title: "A", first_seen: "2026-12-02" });
    const b = role({ title: "B", first_seen: "2026-11-30" });
    expect(filterRoles([a, b], { ...ALL_ON, newOnly: true }, "2026-12-01", today)).toEqual([a]);
  });
});

describe("isStale", () => {
  it("is true after 48 hours", () => {
    expect(isStale("2026-11-29T05:00:00Z", new Date("2026-12-01T06:00:00Z"))).toBe(true);
    expect(isStale("2026-11-29T07:00:00Z", new Date("2026-12-01T06:00:00Z"))).toBe(false);
  });
});

describe("loadSnapshot in development", () => {
  const sample = { generated: "2026-12-02T05:00:00Z", boards_read: 1, counts: {}, roles: [] };
  const reply = (body: string, type: string, status = 200) => new Response(body, { status, headers: { "content-type": type } });
  afterEach(() => vi.unstubAllGlobals());

  it("falls back to the sample when jobs.json is answered with index.html and HTTP 200", async () => {
    vi.stubGlobal("fetch", vi.fn(async (u: string) => u === "jobs.json" ? reply("<!doctype html>", "text/html") : reply(JSON.stringify(sample), "application/json")));
    expect((await loadSnapshot()).boards_read).toBe(1);
  });

  it("falls back when the body is not JSON whatever its content-type says", async () => {
    vi.stubGlobal("fetch", vi.fn(async (u: string) => u === "jobs.json" ? reply("<!doctype html>", "application/json") : reply(JSON.stringify(sample), "application/json")));
    expect((await loadSnapshot()).boards_read).toBe(1);
  });

  it("reads jobs.json when it is JSON", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => reply(JSON.stringify({ ...sample, boards_read: 5 }), "application/json")));
    expect((await loadSnapshot()).boards_read).toBe(5);
  });
});
