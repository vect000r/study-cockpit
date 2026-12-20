import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../lib/api";
import Cards from "./Cards";

const apiPost = vi.fn();
const saveDialog = vi.fn();

vi.mock("../lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../lib/api")>()),
  api: { post: (...args: unknown[]) => apiPost(...args) },
}));
vi.mock("../lib/course", () => ({
  useCourse: () => ({ course: "algebra", setCourse: vi.fn() }),
}));
vi.mock("@tauri-apps/plugin-dialog", () => ({
  save: (...args: unknown[]) => saveDialog(...args),
}));

function renderCards() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Cards />
    </QueryClientProvider>,
  );
}

beforeEach(() => vi.resetAllMocks());

describe("Cards", () => {
  it("syncs the selected course and shows the report", async () => {
    apiPost.mockResolvedValue({
      added: 2,
      updated: 1,
      unchanged: 3,
      orphans: ["sc-1"],
      errors: [],
      synced_at: "now",
    });
    renderCards();
    await userEvent.click(screen.getByRole("button", { name: "Sync to Anki" }));
    expect(apiPost.mock.calls[0].slice(0, 2)).toEqual([
      "/anki/sync",
      { course: "algebra" },
    ]);
    expect((await screen.findByRole("status")).textContent).toContain(
      "2 added, 1 updated, 3 unchanged",
    );
    expect(screen.queryByRole("button", { name: "Export .apkg" })).toBeNull();
  });

  it("offers the export when Anki is not running", async () => {
    apiPost.mockRejectedValueOnce(new ApiError(503, "anki_unreachable"));
    saveDialog.mockResolvedValue("/tmp/algebra.apkg");
    apiPost.mockResolvedValueOnce({ path: "/tmp/algebra.apkg", notes: 4 });
    renderCards();
    await userEvent.click(screen.getByRole("button", { name: "Sync to Anki" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Anki is not running",
    );
    await userEvent.click(screen.getByRole("button", { name: "Export .apkg" }));
    expect(apiPost.mock.calls[1].slice(0, 2)).toEqual([
      "/anki/export",
      { course: "algebra", path: "/tmp/algebra.apkg", overwrite: true },
    ]);
    expect(await screen.findByText("Exported 4 cards.")).toBeTruthy();
  });

  it("explains an unexpected Anki answer", async () => {
    apiPost.mockRejectedValue(new ApiError(502, "anki_bad_response"));
    renderCards();
    await userEvent.click(screen.getByRole("button", { name: "Sync to Anki" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "AnkiConnect add-on is installed",
    );
  });
});
