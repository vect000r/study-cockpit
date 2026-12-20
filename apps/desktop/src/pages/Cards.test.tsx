import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../lib/api";
import Cards from "./Cards";

const apiPost = vi.fn();
const apiGet = vi.fn();
const saveDialog = vi.fn();

vi.mock("../lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../lib/api")>()),
  api: {
    post: (...args: unknown[]) => apiPost(...args),
    get: (...args: unknown[]) => apiGet(...args),
  },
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

beforeEach(() => {
  vi.resetAllMocks();
  apiGet.mockImplementation((path: string) =>
    Promise.resolve(
      path.startsWith("/anki/status")
        ? { synced_at: "2026-12-20T10:00:00+00:00" }
        : path.startsWith("/sources")
        ? [{ doc_id: "d1", title: "Kwasy", source_file: "k.pdf", pages: 10 }]
        : [
            {
              id: "1",
              course: "algebra",
              deck: "Kwasy",
              front: "What is HCl?",
              back: "Hydrochloric acid",
              source: { slug: "kwasy", title: "Kwasy", page: 3, quote: "q" },
            },
          ],
    ),
  );
});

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

  it("lists cards per deck with their source and sync state", async () => {
    renderCards();
    const table = await screen.findByRole("table", { name: "Kwasy" });
    expect(table.textContent).toContain("What is HCl?");
    expect(table.textContent).toContain("Kwasy p. 3");
    expect(table.textContent).toContain("last sync 2026-12-20");
  });

  it("makes cards from the chosen source and pages", async () => {
    apiPost.mockResolvedValue({ proposals: [], rejected: [] });
    renderCards();
    await screen.findByRole("option", { name: "Kwasy" });
    await userEvent.selectOptions(screen.getByLabelText("Source"), "d1");
    await userEvent.type(screen.getByLabelText("Pages"), "3, 4");
    await userEvent.click(screen.getByRole("button", { name: "Make cards" }));
    await userEvent.type(screen.getByLabelText("Deck"), "Kwasy");
    await userEvent.click(screen.getByRole("button", { name: "Generate" }));
    expect(apiPost.mock.calls[0][0]).toBe("/cards/generate");
    expect(apiPost.mock.calls[0][1]).toMatchObject({
      course: "algebra",
      from: { doc_id: "d1", pages: [3, 4] },
    });
  });

  it("explains an unexpected Anki answer", async () => {
    apiPost.mockRejectedValue(new ApiError(502, "anki_bad_response"));
    renderCards();
    await userEvent.click(screen.getByRole("button", { name: "Sync to Anki" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
      "AnkiConnect add-on is installed",
    );
  });

  it("says not synced when Anki was never synced", async () => {
    apiGet.mockImplementation((path: string) =>
      Promise.resolve(
        path.startsWith("/anki/status")
          ? { synced_at: null }
          : path.startsWith("/sources")
            ? []
            : [
                {
                  id: "1",
                  course: "algebra",
                  deck: "Kwasy",
                  front: "f",
                  back: "b",
                  source: null,
                },
              ],
      ),
    );
    renderCards();
    const table = await screen.findByRole("table", { name: "Kwasy" });
    expect(table.textContent).toContain("not synced");
  });

  it("refreshes the Anki column after a sync", async () => {
    apiPost.mockResolvedValue({
      added: 1,
      updated: 0,
      unchanged: 0,
      orphans: [],
      errors: [],
      synced_at: "now",
    });
    renderCards();
    await screen.findByRole("table", { name: "Kwasy" });
    const before = apiGet.mock.calls.filter((call) => String(call[0]).startsWith("/anki/status")).length;
    await userEvent.click(screen.getByRole("button", { name: "Sync to Anki" }));
    await screen.findByRole("status");
    await vi.waitFor(() => {
      const after = apiGet.mock.calls.filter((call) => String(call[0]).startsWith("/anki/status")).length;
      expect(after).toBe(before + 1);
    });
  });
});
