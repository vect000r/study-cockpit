import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { AnswerResult } from "../../lib/schemas";
import AnswerView from "./AnswerView";

const quote = "Kwas solny reaguje z zasadą";

const answered: AnswerResult = {
  status: "answered",
  segments: [
    { text: "Kwas reaguje.", citations: [{ chunk_id: "c1", title: "Kwasy", quote, locations: [{ page: 12, bboxes: [] }] }] },
    { text: "Powstaje sól.", citations: [] },
  ],
  dropped: [{ text: "Zmyślone zdanie.", reason: "no_citation" }],
};

describe("AnswerView", () => {
  it("renders segments with a chip that opens the citation", async () => {
    const open = vi.fn();
    render(<AnswerView result={answered} onOpenCitation={open} />);
    expect(screen.getByText(/Powstaje sól/)).toBeInTheDocument();
    const chip = screen.getByRole("button", { name: /Kwasy, p\. 12/ });
    expect(chip).toHaveAttribute("title", quote);
    await userEvent.click(chip);
    expect(open).toHaveBeenCalledWith(answered.segments[0].citations[0]);
  });

  it("offers Make cards with the cited chunk ids", async () => {
    const make = vi.fn();
    render(<AnswerView result={answered} onOpenCitation={vi.fn()} onMakeCards={make} />);
    await userEvent.click(screen.getByRole("button", { name: "Make cards" }));
    expect(make).toHaveBeenCalledWith(["c1"]);
  });

  it("hides Make cards when nothing handles it", () => {
    render(<AnswerView result={answered} onOpenCitation={vi.fn()} />);
    expect(screen.queryByRole("button", { name: "Make cards" })).toBeNull();
  });

  it("collapses the dropped claims behind a summary", () => {
    render(<AnswerView result={answered} onOpenCitation={vi.fn()} />);
    const summary = screen.getByText("1 claim removed: no supporting passage");
    expect(summary.closest("details")).not.toHaveAttribute("open");
    expect(screen.getByText("Zmyślone zdanie.")).not.toBeVisible();
  });

  it("shows the refusal with a hint", () => {
    render(<AnswerView result={{ status: "refused", segments: [], dropped: [] }} onOpenCitation={vi.fn()} />);
    expect(screen.getByText("Not found in your sources.")).toBeInTheDocument();
    expect(screen.getByText(/widen the scope/)).toBeInTheDocument();
  });
});
