import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { Explainability } from "../components/Intelligence";
import fixture from "./fixtures/investigation.json";

describe("Explainability panel", () => {
  it("shows every agent with confidence labels, rules and missing evidence", () => {
    render(<Explainability inv={fixture} />);
    for (const name of ["Payment Agent", "Fulfilment Agent", "Policy Agent", "Investigation Coordinator"]) expect(screen.getAllByText(new RegExp(name)).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/confidence:/).length).toBe(Object.keys(fixture.explainability).length);
    expect(screen.getByText(/rule-derived label/)).toBeInTheDocument();
    expect(screen.getAllByText("Rules applied").length).toBeGreaterThan(0);
  });
  it("explains when an old investigation has no trace", () => {
    render(<Explainability inv={{}} />);
    expect(screen.getByText(/Explainability not available/)).toBeInTheDocument();
  });
});
