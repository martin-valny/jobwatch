// @vitest-environment node
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

// Review finding: the light theme's "New" tag was 3.96:1. Text tokens must reach 4.5:1 on the ground they sit on.
const css = readFileSync(resolve(__dirname, "styles.css"), "utf8");
const light = css.slice(css.indexOf("@media (prefers-color-scheme: light)"));
const token = (block: string, name: string) => block.match(new RegExp(`--${name}:\\s*(#[0-9a-f]{6})`, "i"))![1];
const lum = (hex: string) => {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
};
const ratio = (a: string, b: string) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
/** The ground under a 10% wash of `ink`, then twice for an open row (wash on wash). */
const wash = (ground: string, ink: string, times = 2) => {
  let g = ground;
  for (let i = 0; i < times; i++) {
    g = "#" + [1, 3, 5].map((k) => Math.round(parseInt(g.slice(k, k + 2), 16) * 0.9 + parseInt(ink.slice(k, k + 2), 16) * 0.1)
      .toString(16).padStart(2, "0")).join("");
  }
  return g;
};

describe("muted text", () => {
  it("stays readable in both themes", () => {
    const dark = css.slice(0, css.indexOf("@media (prefers-color-scheme: light)"));
    expect(ratio(token(dark, "text-4"), token(dark, "ground"))).toBeGreaterThanOrEqual(4.5);
    expect(ratio(token(dark, "text-4"), token(dark, "raised"))).toBeGreaterThanOrEqual(4.5);   // a pressed empty chip
    expect(ratio(token(light, "text-4"), token(light, "ground"))).toBeGreaterThanOrEqual(4.5);
  });
});

describe("light theme contrast", () => {
  it("keeps the New tag at 4.5:1 or more, even on an open row", () => {
    const ground = token(light, "ground"), accent = token(light, "accent"), ink = token(light, "tag-new-ink");
    expect(ratio(ink, wash(ground, accent))).toBeGreaterThanOrEqual(4.5);
  });
});
