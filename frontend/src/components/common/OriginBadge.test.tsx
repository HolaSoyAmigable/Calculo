import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { OriginBadge } from "./OriginBadge";

describe("OriginBadge", () => {
  it("distingue visualmente datos medidos, demo sintético y resultado estimado", () => {
    const { rerender } = render(<OriginBadge origin="measured" />);
    expect(screen.getByText("Dato medido")).toBeDefined();

    rerender(<OriginBadge origin="synthetic_demo" />);
    expect(screen.getByText("Demo sintético")).toBeDefined();

    rerender(<OriginBadge origin="estimated" />);
    expect(screen.getByText("Resultado estimado")).toBeDefined();
  });
});
