import { describe, expect, it } from "vitest";
import { trimBoilerplate } from "./RolePanel";

describe("trimBoilerplate", () => {
  it("drops shouted company headers and section labels", () => {
    expect(trimBoilerplate("ABOUT PROXIMA Proxima builds models.")).toBe("Proxima builds models.");
    expect(trimBoilerplate("Position Summary: Job Description Provides analysis.")).toBe("Provides analysis.");
    expect(trimBoilerplate("About the role: You will build pipelines.")).toBe("You will build pipelines.");
    expect(trimBoilerplate("Builds pipelines.")).toBe("Builds pipelines.");
  });
});
