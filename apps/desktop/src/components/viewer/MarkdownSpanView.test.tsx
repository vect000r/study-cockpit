import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import MarkdownSpanView, { findSpan } from "./MarkdownSpanView";

const text = "Pierwszy akapit.\n\nKwas solny reaguje\nz zasadą i tworzy sól.\n";

describe("MarkdownSpanView", () => {
  it("marks the exact slice, tolerating line breaks in the quote", () => {
    render(<MarkdownSpanView text={text} quote="Kwas solny reaguje z zasadą" />);
    expect(screen.getByText(/Kwas solny reaguje/).tagName).toBe("MARK");
    expect(screen.getByText(/Kwas solny reaguje/).textContent).toBe("Kwas solny reaguje\nz zasadą");
  });

  it("returns the offsets and escapes regex characters", () => {
    expect(findSpan("a (b) c", "(b)")).toEqual([2, 5]);
    expect(findSpan("abc", "xyz")).toBeNull();
  });

  it("renders plain text when the quote is not found", () => {
    const { container } = render(<MarkdownSpanView text={text} quote="brak" />);
    expect(container.querySelector("mark")).toBeNull();
  });
});
