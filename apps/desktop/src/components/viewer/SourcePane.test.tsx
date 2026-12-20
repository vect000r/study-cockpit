import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import SourcePane from "./SourcePane";

const apiGet = vi.fn();
const fetchSidecar = vi.fn();

vi.mock("../../lib/api", () => ({ api: { get: (...args: unknown[]) => apiGet(...args) } }));
vi.mock("../../lib/files", () => ({
  docIdOf: (chunkId: string) => chunkId.split(":")[0],
  fetchSidecar: (...args: unknown[]) => fetchSidecar(...args),
}));

const citation = {
  chunk_id: `${"a".repeat(64)}:0`,
  title: "Notatki",
  quote: "Kwas solny reaguje",
  locations: [{ page: null, bboxes: [] }],
};

beforeEach(() => {
  apiGet.mockImplementation((path: string) =>
    Promise.resolve(
      path === "/config"
        ? { vault_path: "/home/u/My Vault", courses_dir: "Courses" }
        : { title: "Notatki", source_file: "notatki.md", course: "Chemia", slug: "notatki" },
    ),
  );
  fetchSidecar.mockResolvedValue(new Response("Wstęp. Kwas solny reaguje z zasadą."));
});

describe("SourcePane", () => {
  it("shows the marked span and an Obsidian link for a note source", async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <SourcePane citation={citation} onClose={vi.fn()} />
      </QueryClientProvider>,
    );
    expect((await screen.findByText("Kwas solny reaguje")).tagName).toBe("MARK");
    expect(fetchSidecar).toHaveBeenCalledWith(`/sources/${"a".repeat(64)}/markdown`);
    const link = await screen.findByRole("link", { name: "Open in Obsidian" });
    expect(link).toHaveAttribute(
      "href",
      "obsidian://open?vault=My%20Vault&file=Courses%2FChemia%2FSources%2Fnotatki",
    );
  });

  it("offers Make cards for the whole note source with its own course", async () => {
    const make = vi.fn();
    render(
      <QueryClientProvider client={new QueryClient()}>
        <SourcePane citation={citation} onClose={vi.fn()} onMakeCards={make} />
      </QueryClientProvider>,
    );
    await userEvent.click(await screen.findByRole("button", { name: "Make cards from this source" }));
    expect(make).toHaveBeenCalledWith("Chemia", { doc_id: "a".repeat(64) });
  });

  it("hides Make cards when nothing handles it", async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <SourcePane citation={citation} onClose={vi.fn()} />
      </QueryClientProvider>,
    );
    await screen.findByText("Kwas solny reaguje");
    expect(screen.queryByRole("button", { name: /Make cards/ })).toBeNull();
  });
});
