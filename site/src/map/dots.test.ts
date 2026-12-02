import { describe, expect, it } from "vitest";
import { ALL_LAND_IDS } from "./regions";
import { DOTS, DOT_H, DOT_W, dotGroups, litDots } from "./dots";

describe("dotted world map", () => {
  it("has dots on land only, inside the frame", () => {
    expect(DOTS.length).toBeGreaterThan(800);
    for (const [x, y, id] of DOTS) {
      expect(x >= 0 && x <= DOT_W && y >= 0 && y <= DOT_H).toBe(true);
      expect(ALL_LAND_IDS.has(id)).toBe(true);
    }
  });

  it("lights the dots of the groups switched on", () => {
    const us = litDots(["us"], []);
    expect(us.size).toBeGreaterThan(20);
    for (const i of us) expect(["840", "124"]).toContain(DOTS[i][2]);
    expect(litDots(["unclear"], []).size).toBe(0);
    expect(litDots(["worldwide"], []).size).toBe(DOTS.length);
  });
});

describe("dotGroups", () => {
  it("colours each dot by the most specific group that covers it", () => {
    const m = dotGroups(["worldwide", "europe"], []);
    expect(m.size).toBe(DOTS.length);
    const de = DOTS.findIndex(([, , id]) => id === "276");
    const br = DOTS.findIndex(([, , id]) => id === "076");
    expect(m.get(de)).toBe("europe");
    expect(m.get(br)).toBe("worldwide");
    const c = dotGroups(["europe", "countries"], ["Germany"]);
    expect(c.get(de)).toBe("countries");
    expect(dotGroups(["unclear"], []).size).toBe(0);
  });
});
