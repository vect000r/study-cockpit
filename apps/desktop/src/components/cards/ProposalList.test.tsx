import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Generated } from "../../lib/schemas";
import ProposalList from "./ProposalList";

const apiPost = vi.fn();

vi.mock("../../lib/api", () => ({
  ApiError: class extends Error {
    code = "network";
  },
  api: { post: (...args: unknown[]) => apiPost(...args) },
}));

function proposal(front: string, duplicate = false) {
  return {
    front,
    back: `back of ${front}`,
    chunk_id: `c-${front}`,
    quote: `quote of ${front}`,
    page: 3,
    slug: "kwasy",
    title: "Kwasy",
    duplicate,
  };
}

const generated: Generated = {
  proposals: [
    proposal("one"),
    proposal("two"),
    proposal("three"),
    proposal("four", true),
  ],
  rejected: [
    {
      front: "ghost",
      back: "b",
      chunk_id: "x",
      quote: "invented words here",
      reason: "not_found",
    },
  ],
};

const onSaved = vi.fn();

function renderIt() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ProposalList
        generated={generated}
        course="Chemia"
        deck="Kwasy"
        onSaved={onSaved}
      />
    </QueryClientProvider>,
  );
}

function sent() {
  return apiPost.mock.calls[0][1] as {
    proposals: { front: string; chunk_id: string }[];
  };
}

beforeEach(() => {
  vi.resetAllMocks();
  apiPost.mockResolvedValue({ added: [{}, {}, {}], rejected: [] });
});

describe("ProposalList", () => {
  it("edits cards and accepts only the selected ones", async () => {
    renderIt();
    const fronts = screen.getAllByRole("textbox", { name: "Front" });
    await userEvent.clear(fronts[0]);
    await userEvent.type(fronts[0], "edited");
    await userEvent.click(
      screen.getAllByRole("checkbox", { name: "Select" })[2],
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Accept selected (2)" }),
    );
    expect(apiPost.mock.calls[0][0]).toBe("/cards/accept");
    expect(apiPost.mock.calls[0][1]).toMatchObject({
      course: "Chemia",
      deck: "Kwasy",
    });
    expect(sent().proposals.map((item) => item.front)).toEqual([
      "edited",
      "two",
    ]);
    expect(onSaved).toHaveBeenCalledWith(3);
  });

  it("locks the buttons after saving and lists cards the server refused", async () => {
    apiPost.mockResolvedValue({
      added: [{}],
      rejected: [
        {
          front: "one",
          back: "b",
          chunk_id: "c",
          quote: "q",
          reason: "bad_source",
        },
      ],
    });
    renderIt();
    await userEvent.click(
      screen.getByRole("button", { name: "Accept all valid" }),
    );
    expect(await screen.findByText(/Not saved: one \(bad_source\)/)).toBeVisible();
    expect(screen.getByRole("button", { name: "Accept all valid" })).toBeDisabled();
    expect(apiPost).toHaveBeenCalledTimes(1);
  });

  it("greys out rejected cards with the reason and never sends them", async () => {
    renderIt();
    const ghost = screen.getByText("ghost").closest("li");
    expect(ghost).toHaveAttribute("aria-disabled", "true");
    expect(ghost?.querySelector("input")).toBeDisabled();
    expect(screen.getByText("Not usable: not_found")).toBeInTheDocument();
    await userEvent.click(
      screen.getByRole("button", { name: "Accept all valid" }),
    );
    expect(sent().proposals.map((item) => item.chunk_id)).not.toContain("x");
  });

  it("marks duplicates and leaves them unselected", async () => {
    renderIt();
    expect(screen.getByText("Duplicate")).toBeInTheDocument();
    expect(
      screen.getAllByRole("checkbox", { name: "Select" })[3],
    ).not.toBeChecked();
    await userEvent.click(
      screen.getByRole("button", { name: "Accept all valid" }),
    );
    expect(sent().proposals).toHaveLength(3);
  });

  it("drops a discarded card from the request", async () => {
    renderIt();
    await userEvent.click(
      screen.getAllByRole("button", { name: "Discard" })[1],
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Accept all valid" }),
    );
    expect(sent().proposals.map((item) => item.front)).toEqual([
      "one",
      "three",
    ]);
  });

  it("shows the source chip with the quote", () => {
    renderIt();
    const chip = screen.getAllByRole("button", {
      name: "Source Kwasy p. 3",
    })[0];
    expect(chip).toHaveAttribute("title", "quote of one");
  });
});
