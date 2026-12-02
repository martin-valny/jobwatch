// @vitest-environment node
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

// Text tokens must reach 4.5:1 on every ground they sit on, in both themes.
const css = readFileSync(resolve(__dirname, "styles.css"), "utf8");
const darkAt = css.indexOf(':root[data-theme="dark"]');
const light = css.slice(css.indexOf(":root {"), darkAt);
const dark = css.slice(darkAt, css.indexOf("}", darkAt));
const token = (block: string, name: string) => block.match(new RegExp(`--${name}:\\s*(#[0-9a-f]{6})`, "i"))![1];
const lum = (hex: string) => {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
};
const ratio = (a: string, b: string) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
/** The ground under a wash of `ink` at `alpha`. */
const wash = (ground: string, ink: string, alpha: number) =>
  "#" + [1, 3, 5].map((k) => Math.round(parseInt(ground.slice(k, k + 2), 16) * (1 - alpha) + parseInt(ink.slice(k, k + 2), 16) * alpha)
    .toString(16).padStart(2, "0")).join("");

describe.each([["light", light, 0.09], ["dark", dark, 0.12]] as const)("%s theme", (_name, block, accentAlpha) => {
  const ground = token(block, "ground"), raised = token(block, "raised"), accent = token(block, "accent");
  it("keeps text, secondary text and muted text readable on the ground and raised surfaces", () => {
    for (const t of ["text", "text-2", "text-3", "text-4"])
      for (const bg of [ground, raised]) expect(ratio(token(block, t), bg), `${t} on ${bg}`).toBeGreaterThanOrEqual(4.5);
  });
  it("keeps text readable on an open row, which carries the accent wash", () => {
    const open = wash(ground, accent, accentAlpha);
    for (const t of ["text", "text-2", "text-3"]) expect(ratio(token(block, t), open), t).toBeGreaterThanOrEqual(4.5);
  });
  it("keeps the accent usable as a focus ring and a link (3:1)", () => {
    expect(ratio(accent, ground)).toBeGreaterThanOrEqual(3);
  });
});
