import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import { App } from "../App";

afterEach(() => { cleanup(); window.location.hash = ""; });

describe("How it works", () => {
  it("is reached by its hash route and shows the measured accuracy with its question", () => {
    window.location.hash = "#/how-it-works";
    render(<App />);
    expect(screen.getByRole("heading", { level: 1, name: "How jobwatch works" })).toBeInTheDocument();
    const table = screen.getByRole("table");
    expect(within(table).getByRole("row", { name: /Rules alone.*8 of 12/ })).toBeInTheDocument();
    expect(within(table).getByRole("row", { name: /Rules plus model, reading 1.*12 of 12/ })).toBeInTheDocument();
    expect(screen.getByText(/whether a role open to someone living in Czechia reaches the top group/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /eval\/README\.md/ }))
      .toHaveAttribute("href", "https://github.com/martin-valny/jobwatch/blob/main/eval/README.md");
    expect(screen.getByRole("link", { name: "How it works" })).toHaveAttribute("aria-current", "page");
  });
});
