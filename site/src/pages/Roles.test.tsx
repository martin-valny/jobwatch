import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { Roles } from "./Roles";
import type { Role, Snapshot } from "../types";

function role(i: number, over: Partial<Role>): Role {
  return {
    key: `k${i}`, title: `Role ${i}`, company: `Company ${i}`, url: `https://example.org/${i}`, system: "Ashby",
    posted: "2026-11-30", first_seen: "2026-12-01", locations: ["Remote"], groups: ["europe"], countries: [],
    evidence: "Listed as: Remote, Europe", summary: "", excerpt: "", broad: false, student: false, ...over,
  };
}

const ROLES = [
  role(1, { title: "Computational Biologist", company: "Proxima", groups: ["worldwide"] }),
  role(2, { title: "ML Scientist", company: "Cradle", groups: ["europe"], summary: "Builds protein models." }),
  role(3, { title: "Bioinformatics Scientist", company: "Natera", groups: ["us"], excerpt: "Analyses tumour DNA." }),
  role(4, { title: "Bioinformatics Intern", company: "Institute", groups: ["europe"], student: true }),
  role(5, { title: "Bare Role", company: "Nowhere", groups: ["europe"], posted: "", first_seen: "", evidence: "" }),
  role(6, { title: "Odd Link Role", company: "Mallory", groups: ["europe"], url: "javascript:alert(1)" }),
  role(7, { title: "AI Biologist", company: "Latch", groups: ["worldwide", "us"], excerpt: "ABOUT LATCH Latch builds benchmarks for agents.",
    evidence: "Listed as: San Francisco (preferred); the posting says: “Outside the US: contractor.”" }),
];
const NOW = new Date("2026-12-02T08:00:00Z");

function snapshot(over: Partial<Snapshot> = {}): Snapshot {
  return { generated: "2026-12-02T05:41:00Z", boards_read: 9859,
    counts: { worldwide: 1, europe: 3, countries: 0, us: 1, elsewhere: 0, unclear: 0 }, roles: ROLES, ...over };
}

async function show(snap: Snapshot | Error = snapshot()) {
  render(<Roles load={() => (snap instanceof Error ? Promise.reject(snap) : Promise.resolve(snap))} now={NOW} />);
  return screen.findByRole("heading", { level: 1 });
}

afterEach(() => { cleanup(); localStorage.clear(); vi.restoreAllMocks(); window.history.replaceState(null, "", "/"); });

describe("Roles page", () => {
  it("shows the legend in order with counts, Worldwide and Europe-wide on", async () => {
    await show();
    const legend = screen.getByRole("group", { name: /where the role can be done from/i });   // the sidebar
    const buttons = within(legend).getAllByRole("button");
    expect(buttons.map((b) => b.getAttribute("data-group")))
      .toEqual(["worldwide", "europe", "countries", "us", "elsewhere", "unclear"]);
    expect(buttons.map((b) => b.getAttribute("aria-pressed")))
      .toEqual(["true", "true", "true", "true", "true", "false"]);   // all but Unclear
    expect(buttons[3]).toHaveTextContent("2");
  });

  it("counts only the roles the visitor can see", async () => {
    const extra = role(9, { title: "Broad US Role", groups: ["us"], broad: true });
    await show(snapshot({ roles: [...ROLES, extra], counts: { worldwide: 1, europe: 4, countries: 0, us: 2, elsewhere: 0, unclear: 0 } }));
    const us = screen.getByRole("button", { name: /US & Canada/ });
    expect(us).toHaveTextContent(/US & Canada\s*2$/);
    fireEvent.click(screen.getByRole("button", { name: /Broader matches/ }));
    expect(us).toHaveTextContent(/US & Canada\s*3$/);
  });

  it("filters by group and updates the count", async () => {
    await show();
    expect(screen.getByText("Bioinformatics Scientist")).toBeInTheDocument();
    expect(screen.getByText("7 roles")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^US & Canada/ }));
    expect(screen.queryByText("Bioinformatics Scientist")).not.toBeInTheDocument();
    expect(screen.getByText("6 roles")).toBeInTheDocument();
  });

  it("says what hides everything and offers to show all groups", async () => {
    await show();
    for (const g of [/^Worldwide/, /^Europe-wide/, /^Specific countries/, /^US & Canada/, /^Outside Europe/])
      fireEvent.click(screen.getByRole("button", { name: g }));
    expect(screen.getByText("No roles match: every group is switched off.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Show all groups" }));
    expect(screen.getByText("Bioinformatics Scientist")).toBeInTheDocument();
  });

  it("tags student roles", async () => {
    await show();
    const row = screen.getByText("Bioinformatics Intern").closest("[data-row]") as HTMLElement;
    expect(within(row).getByText("Student / intern")).toBeInTheDocument();
  });

  it("opens a role in a side panel with its map, summary, evidence and Apply link", async () => {
    await show();
    fireEvent.click(screen.getByRole("button", { name: /ML Scientist/ }));
    const panel = screen.getByRole("dialog", { name: "ML Scientist" });
    expect(within(panel).getByText("Builds protein models.")).toBeInTheDocument();
    expect(within(panel).getByText("From the location field")).toBeInTheDocument();
    expect(within(panel).getByText("Remote, Europe")).toBeInTheDocument();
    expect(within(panel).getByRole("img", { name: /Europe-wide/ })).toBeInTheDocument();
    const apply = within(panel).getByRole("link", { name: /Apply on Cradle/ });
    expect(apply).toHaveAttribute("href", "https://example.org/2");
    expect(apply).toHaveAttribute("target", "_blank");
    expect(apply.getAttribute("rel")).toContain("noopener");
  });

  it("closes the panel with Esc and returns focus to the role", async () => {
    await show();
    const row = screen.getByRole("button", { name: /ML Scientist/ });
    fireEvent.click(row);
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(document.activeElement).toBe(row);
  });

  it("closes the panel when its role is filtered away", async () => {
    await show();
    fireEvent.click(screen.getByRole("button", { name: /ML Scientist/ }));
    fireEvent.click(screen.getByRole("button", { name: /^Europe-wide/ }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("moves through roles with the keyboard like Linear", async () => {
    await show();
    fireEvent.keyDown(window, { key: "/" });
    expect(document.activeElement).toBe(screen.getByRole("searchbox"));
    fireEvent.keyDown(screen.getByRole("searchbox"), { key: "j" });                 // typing: no movement
    expect(document.querySelector(".row.is-cursor")).toBeNull();
    (document.activeElement as HTMLElement).blur();
    const titles = screen.getAllByRole("button", { name: /./ }).filter((b) => b.classList.contains("row-title"))
      .map((b) => b.textContent);
    fireEvent.keyDown(window, { key: "j" });
    fireEvent.keyDown(window, { key: "j" });
    fireEvent.keyDown(window, { key: "k" });
    fireEvent.keyDown(window, { key: "Enter" });
    expect(screen.getByRole("dialog", { name: titles[0]! })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "ArrowDown" });                             // the open panel follows
    expect(screen.getByRole("dialog", { name: titles[1]! })).toBeInTheDocument();
  });

  it("leaves Enter alone on buttons and links", async () => {
    await show();
    const row = screen.getByRole("button", { name: /ML Scientist/ });
    fireEvent.click(row);
    fireEvent.keyDown(window, { key: "Escape" });
    const pill = screen.getByRole("button", { name: /^Europe-wide/ });
    pill.focus();
    fireEvent.keyDown(pill, { key: "Enter" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("is a real dialog on a phone: modal, focus kept inside, the page behind inert", async () => {
    window.matchMedia = ((q: string) => ({ matches: q.includes("max-width: 720px"), media: q,
      addEventListener() {}, removeEventListener() {} })) as never;
    await show();
    fireEvent.click(screen.getByRole("button", { name: /ML Scientist/ }));
    const panel = screen.getByRole("dialog", { name: "ML Scientist" });
    expect(panel).toHaveAttribute("aria-modal", "true");
    expect(document.querySelector("main")).toHaveAttribute("inert");
    const apply = within(panel).getByRole("link", { name: /Apply on Cradle/ });
    apply.focus();
    fireEvent.keyDown(apply, { key: "Tab" });
    expect(document.activeElement).toBe(within(panel).getByRole("button", { name: "Close" }));
    fireEvent.keyDown(window, { key: "Escape" });
    expect(document.querySelector("main")).not.toHaveAttribute("inert");
    delete (window as { matchMedia?: unknown }).matchMedia;
  });

  it("counts follow the filters", async () => {
    await show();
    expect(screen.getByText("7 roles")).toBeInTheDocument();                  // every group but Unclear
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "Natera" } });
    expect(screen.getByRole("button", { name: /^US & Canada/ })).toHaveTextContent(/1$/);
    expect(screen.getByRole("button", { name: /^Europe-wide/ })).toHaveTextContent(/0$/);
    expect(screen.getByText("1 role")).toBeInTheDocument();
  });

  it("opens with the placement and its evidence, and trims company boilerplate", async () => {
    await show();
    fireEvent.click(screen.getByRole("button", { name: /AI Biologist/ }));
    const panel = screen.getByRole("dialog", { name: "AI Biologist" });
    const evidence = within(panel).getByText(/Outside the US: contractor/);
    const text = within(panel).getByText("Latch builds benchmarks for agents.");
    expect(evidence.compareDocumentPosition(text) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(panel.textContent).not.toMatch(/ABOUT LATCH/);
    expect(within(panel).getByText("Outside the US: contractor.").tagName).toBe("MARK");
  });

  it("lists the keyboard shortcuts in the footer", async () => {
    await show();
    expect(screen.getByRole("contentinfo")).toHaveTextContent(/search.*move.*open.*close/i);
  });

  it("keeps the filters in the link", async () => {
    window.location.hash = "#/?g=us&new=1";
    await show();
    const pressed = screen.getAllByRole("button").filter((b) => b.getAttribute("data-group") && b.getAttribute("aria-pressed") === "true");
    expect(pressed.map((b) => b.getAttribute("data-group"))).toEqual(["us"]);
    expect(screen.getByRole("button", { name: /^New/ })).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: /^Europe-wide/ }));
    expect(window.location.hash).toBe("#/?g=europe,us&new=1");
    window.location.hash = "";
  });

  it("disables New when nothing is new", async () => {
    localStorage.setItem("jobwatch.prefs.v1", JSON.stringify({ lastVisit: "2026-12-05" }));
    await show();
    expect(screen.getByRole("button", { name: /^New/ })).toBeDisabled();
  });

  it("says where each placement came from", async () => {
    await show();
    fireEvent.click(screen.getByRole("button", { name: /AI Biologist/ }));
    const panel = screen.getByRole("dialog", { name: "AI Biologist" });
    expect(within(panel).getByText("From the location field")).toBeInTheDocument();
    expect(within(panel).getByText("San Francisco (preferred)")).toBeInTheDocument();
    expect(within(panel).getByText("From the posting")).toBeInTheDocument();
    expect(within(panel).getByText("Outside the US: contractor.").tagName).toBe("MARK");
  });

  it("keeps rows steady: no evidence swapped in on hover", async () => {
    await show();
    const row = screen.getByText("AI Biologist").closest("[data-row]") as HTMLElement;
    expect(within(row).queryByText("Outside the US: contractor.")).not.toBeInTheDocument();
    expect(within(row).getByText("Latch")).toBeInTheDocument();
  });

  it("opens with the list, one intro line and no hero or map", async () => {
    await show();
    const intro = screen.getByText(/boards read/);
    expect(intro).toHaveTextContent("9,859 boards read · new first, then most recently posted · How it works");
    expect(within(intro).getByRole("link", { name: "How it works" })).toHaveAttribute("href", "#/how-it-works");
    expect(intro.textContent).not.toMatch(/quoting/i);
    expect(document.querySelector(".dotmap, .map-band, .lede")).toBeNull();
    for (const col of ["Company", "Where", "Posted"]) expect(screen.getByText(col)).toBeInTheDocument();
  });

  it("marks new roles with a dot, not a tag, and always shows where", async () => {
    await show();
    const row = screen.getByText("ML Scientist").closest("[data-row]") as HTMLElement;
    expect(row.querySelector(".new-dot")).not.toBeNull();
    expect(row.querySelector(".tag-new")).toBeNull();
    expect(within(row).getByText("Europe-wide")).toBeInTheDocument();
  });

  it("pushes the list aside for the panel instead of covering it", async () => {
    await show();
    expect(document.querySelector(".app")).not.toHaveClass("has-panel");
    fireEvent.click(screen.getByRole("button", { name: /ML Scientist/ }));
    expect(document.querySelector(".app")).toHaveClass("has-panel");
    expect(document.querySelector(".app > .panel")).not.toBeNull();
  });

  it("flips the theme from the header and remembers it", async () => {
    await show();
    const toggle = screen.getByRole("button", { name: /dark theme/ });
    fireEvent.click(toggle);
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(localStorage.getItem("jobwatch.theme")).toBe("dark");
    fireEvent.click(screen.getByRole("button", { name: /light theme/ }));
    expect(document.documentElement.dataset.theme).toBe("light");
  });

  it("falls back to the posting excerpt when there is no summary", async () => {
    await show();
    fireEvent.click(screen.getByRole("button", { name: /Bioinformatics Scientist/ }));
    expect(screen.getByText("Analyses tumour DNA.")).toBeInTheDocument();
  });

  it("never links to anything but a web address", async () => {
    await show();
    fireEvent.click(screen.getByRole("button", { name: /Odd Link Role/ }));
    expect(screen.queryByRole("link", { name: /Apply on Mallory/ })).not.toBeInTheDocument();
    expect(document.querySelector('a[href^="javascript"]')).toBeNull();
  });

  it("renders a role with missing fields cleanly", async () => {
    await show();
    fireEvent.click(screen.getByRole("button", { name: /Bare Role/ }));
    expect(document.body.textContent).not.toMatch(/undefined|null|Invalid Date|NaN|\(\)|\[\]/);
  });

  it("works when browser storage throws", async () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("blocked"); });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("blocked"); });
    await show();
    expect(screen.getByText("Bioinformatics Scientist")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^US & Canada/ }));
    expect(screen.queryByText("Bioinformatics Scientist")).not.toBeInTheDocument();
  });

  it("remembers the day of the data seen, not the visitor's clock", async () => {
    // Review finding: a visit before the morning run stored today's date, so that day's roles were never New.
    await show(snapshot({ generated: "2026-12-01T05:41:00Z" }));      // NOW is 2026-12-02 08:00 UTC
    window.dispatchEvent(new Event("pagehide"));
    expect(JSON.parse(localStorage.getItem("jobwatch.prefs.v1")!).lastVisit).toBe("2026-12-01");
    fireEvent.click(screen.getByRole("button", { name: /US & Canada/ }));   // a later filter change keeps it
    expect(JSON.parse(localStorage.getItem("jobwatch.prefs.v1")!).lastVisit).toBe("2026-12-01");
  });

  it("says when the list is out of date", async () => {
    await show(snapshot({ generated: "2026-11-29T05:41:00Z" }));
    expect(screen.getByText(/This list was last updated on 29 Nov 2026/)).toBeInTheDocument();
  });

  it("says when the list cannot be loaded", async () => {
    render(<Roles load={() => Promise.reject(new Error("HTTP 404"))} now={NOW} />);
    expect(await screen.findByText("The role list could not be loaded.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /source code/i })).toHaveAttribute("href", expect.stringContaining("github.com"));
  });

  it("shows only one group on Shift-click", async () => {
    await show();
    fireEvent.click(screen.getByRole("button", { name: /^US & Canada/ }), { shiftKey: true });
    const pressed = screen.getAllByRole("button").filter((b) => b.getAttribute("data-group") && b.getAttribute("aria-pressed") === "true");
    expect(pressed.map((b) => b.getAttribute("data-group"))).toEqual(["us"]);
    expect(document.querySelector(".side-note")).toHaveTextContent("1 of 6 groups shown");
    fireEvent.click(screen.getByRole("button", { name: "Show all" }));
    expect(document.querySelector(".side-note")).toBeNull();
  });

  it("sorts by how open a role is, or by company", async () => {
    await show();
    const titles = () => [...document.querySelectorAll(".row-title")].map((b) => b.textContent);
    fireEvent.change(screen.getByRole("combobox", { name: "Sort roles" }), { target: { value: "where" } });
    expect(["Computational Biologist", "AI Biologist"]).toContain(titles()[0]);   // Worldwide first
    fireEvent.change(screen.getByRole("combobox", { name: "Sort roles" }), { target: { value: "company" } });
    expect(titles()[0]).toBe("ML Scientist");                                // Cradle is first A to Z
  });

  it("offers a retry when the list cannot be loaded", async () => {
    const load = vi.fn().mockRejectedValueOnce(new Error("HTTP 404")).mockResolvedValue(snapshot());
    render(<Roles load={load} now={NOW} />);
    fireEvent.click(await screen.findByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Bioinformatics Scientist")).toBeInTheDocument();
    expect(load).toHaveBeenCalledTimes(2);
  });
});
