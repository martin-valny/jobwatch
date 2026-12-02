import { describe, expect, it } from "vitest";
import { ALL_LAND_IDS } from "./regions";
import type { GroupId } from "../types";
import { DOTS, DOT_H, DOT_W, dotGroups, dotRegion, litDots, rolesDensity, rolesDots } from "./dots";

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

describe("the map as a filter", () => {
  it("lights only where the shown roles can be done from", () => {
    const de = DOTS.findIndex(([, , id]) => id === "276");
    const us = DOTS.findIndex(([, , id]) => id === "840");
    const m = rolesDots([{ groups: ["countries"], countries: ["Germany"] }]);
    expect(m.has(de)).toBe(true);
    expect(m.has(us)).toBe(false);
    expect(rolesDots([]).size).toBe(0);
  });

  it("lights the picked groups fully and the roles' other places dimly", () => {
    const de = DOTS.findIndex(([, , id]) => id === "276");
    const us = DOTS.findIndex(([, , id]) => id === "840");
    const m = rolesDots([{ groups: ["europe", "us"], countries: [] }], ["europe"]);
    expect(m.get(de)).toBe("europe");
    expect(m.get(us)).toBe("dim");
  });

  it("knows which group a clicked region belongs to", () => {
    expect(dotRegion(DOTS.findIndex(([, , id]) => id === "276"))).toBe("europe");
    expect(dotRegion(DOTS.findIndex(([, , id]) => id === "124"))).toBe("us");
    expect(dotRegion(DOTS.findIndex(([, , id]) => id === "076"))).toBe("elsewhere");
  });
});

describe("the map as density", () => {
  it("is brighter where more of the shown roles can be done from", () => {
    const de = DOTS.findIndex(([, , id]) => id === "276");
    const us = DOTS.findIndex(([, , id]) => id === "840");
    const br = DOTS.findIndex(([, , id]) => id === "076");
    const roles: { groups: GroupId[]; countries: string[] }[] = [...Array(9)].map(() => ({ groups: ["us"], countries: [] }));
    roles.push({ groups: ["europe"], countries: [] });
    const m = rolesDensity(roles);
    expect(m.get(us)).toBe(4);
    expect(m.get(de)!).toBeGreaterThanOrEqual(1);
    expect(m.get(de)!).toBeLessThan(4);
    expect(m.has(br)).toBe(false);
    expect(rolesDensity([]).size).toBe(0);
  });
});
