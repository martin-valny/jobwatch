import { describe, expect, it } from "vitest";
import { ALL_LAND_IDS, EUROPE_IDS, mapFocus, shadedIds } from "./regions";

describe("shadedIds", () => {
  it("shades Europe for Europe-wide roles", () => {
    const s = shadedIds(["europe"], []);
    expect(s.has("276")).toBe(true);   // Germany
    expect(s.has("203")).toBe(true);   // Czechia
    expect(s.has("840")).toBe(false);  // United States
  });

  it("shades exactly the US and Canada", () => {
    expect(shadedIds(["us"], [])).toEqual(new Set(["840", "124"]));
  });

  it("shades the named countries only", () => {
    expect(shadedIds(["countries"], ["Czechia", "Cyprus"])).toEqual(new Set(["203", "196"]));
    expect(shadedIds(["countries"], ["Atlantis"])).toEqual(new Set());
  });

  it("shades every land for worldwide roles", () => {
    expect(shadedIds(["worldwide"], [])).toEqual(ALL_LAND_IDS);
  });

  it("shades everything outside Europe and the US for elsewhere", () => {
    const s = shadedIds(["elsewhere"], []);
    expect(s.has("076")).toBe(true);   // Brazil
    for (const id of [...EUROPE_IDS, "840", "124"]) expect(s.has(id)).toBe(false);
  });

  it("shades nothing for unclear roles (the map is hatched instead)", () => {
    expect(shadedIds(["unclear"], [])).toEqual(new Set());
  });

  it("joins the groups of a role in two", () => {
    const s = shadedIds(["europe", "us"], []);
    expect(s.has("840") && s.has("276")).toBe(true);
  });
});

describe("mapFocus", () => {
  it("zooms to Europe only when everything shaded is in Europe", () => {
    expect(mapFocus(["europe"])).toBe("europe");
    expect(mapFocus(["countries"])).toBe("europe");
    expect(mapFocus(["europe", "us"])).toBe("world");
    expect(mapFocus(["worldwide"])).toBe("world");
    expect(mapFocus(["unclear"])).toBe("world");
  });
});
