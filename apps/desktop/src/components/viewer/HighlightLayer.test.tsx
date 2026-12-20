import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import HighlightLayer from "./HighlightLayer";

const boxes = [[10, 20, 110, 60]];

function firstBox(scale: number) {
  const { container } = render(<HighlightLayer boxes={boxes} scale={scale} />);
  return container.querySelector<HTMLElement>(".highlight-box")!.style;
}

describe("HighlightLayer", () => {
  it("positions a box in PDF points at scale 1", () => {
    const style = firstBox(1);
    expect([style.left, style.top, style.width, style.height]).toEqual(["10px", "20px", "100px", "40px"]);
  });

  it("scales every coordinate at 1.5", () => {
    const style = firstBox(1.5);
    expect([style.left, style.top, style.width, style.height]).toEqual(["15px", "30px", "150px", "60px"]);
  });
});
