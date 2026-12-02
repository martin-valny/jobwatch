// @vitest-environment node
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

// Review finding: #root was empty, so a slow phone showed a blank page until the script ran.
describe("index.html", () => {
  it("shows the header, the title and placeholder rows before any script runs", () => {
    const html = readFileSync(resolve(__dirname, "../index.html"), "utf8");
    const root = html.slice(html.indexOf('<div id="root">'), html.indexOf("</main>"));
    expect(root).toContain('class="bar"');
    expect(root).toContain("Remote roles in computational biology");
    expect(root.match(/class="skeleton-row"/g)?.length ?? 0).toBeGreaterThanOrEqual(5);
    expect(html).toMatch(/<link rel="preload" href="jobs.json" as="fetch" crossorigin/);
  });
});
