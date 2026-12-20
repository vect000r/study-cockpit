import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import GenerateDialog from "./GenerateDialog";

const apiPost = vi.fn();

vi.mock("../../lib/api", () => ({
  ApiError: class extends Error {
    code: string;
    constructor(_status: number, code: string) {
      super(code);
      this.code = code;
    }
  },
  api: { post: (...args: unknown[]) => apiPost(...args) },
}));

function renderIt() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <GenerateDialog
        course="Chemia"
        origin={{ chunk_ids: ["c1"] }}
        onClose={() => undefined}
      />
    </QueryClientProvider>,
  );
}

beforeEach(() => vi.resetAllMocks());

describe("GenerateDialog", () => {
  it("needs a deck, then sends count, style and the origin", async () => {
    apiPost.mockResolvedValue({ proposals: [], rejected: [] });
    renderIt();
    const generate = screen.getByRole("button", { name: "Generate" });
    expect(generate).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Deck"), "Kwasy");
    await userEvent.selectOptions(screen.getByLabelText("Style"), "cloze");
    await userEvent.click(generate);
    expect(apiPost.mock.calls[0].slice(0, 2)).toEqual([
      "/cards/generate",
      {
        course: "Chemia",
        from: { chunk_ids: ["c1"] },
        count: 5,
        style: "cloze",
      },
    ]);
  });

  it("explains a rate limit in plain words", async () => {
    const { ApiError } = await import("../../lib/api");
    apiPost.mockRejectedValue(new ApiError(429, "rate_limited"));
    renderIt();
    await userEvent.type(screen.getByLabelText("Deck"), "Kwasy");
    await userEvent.click(screen.getByRole("button", { name: "Generate" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Too many runs this hour.",
    );
  });

  it("keeps the deck from generate time and the server notice after saving", async () => {
    apiPost.mockResolvedValueOnce({
      proposals: [
        {
          front: "one",
          back: "b",
          chunk_id: "c1",
          quote: "some quoted words",
          page: 1,
          slug: "s",
          title: "T",
          duplicate: false,
        },
      ],
      rejected: [],
    });
    apiPost.mockResolvedValueOnce({
      added: [],
      rejected: [
        { front: "one", back: "b", chunk_id: "c1", quote: "q", reason: "bad_source" },
      ],
    });
    renderIt();
    await userEvent.type(screen.getByLabelText("Deck"), "Kwasy");
    await userEvent.click(screen.getByRole("button", { name: "Generate" }));
    await userEvent.type(screen.getByLabelText("Deck"), "2");
    await userEvent.click(await screen.findByRole("button", { name: "Accept all valid" }));
    expect(await screen.findByText(/Not saved: one/)).toBeVisible();
    expect(apiPost.mock.calls[1][1]).toMatchObject({ deck: "Kwasy" });
  });
});
