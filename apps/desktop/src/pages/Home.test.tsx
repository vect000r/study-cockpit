import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import Home from "./Home";

const apiGet = vi.fn();

vi.mock("../lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../lib/api")>()),
  api: { get: (...args: unknown[]) => apiGet(...args), post: vi.fn() },
}));
vi.mock("../lib/course", () => ({
  useCourse: () => ({ course: "Fizyka", setCourse: vi.fn() }),
}));
vi.mock("../components/ImportDropzone", () => ({ default: () => <div>dropzone</div> }));
vi.mock("../components/JobList", () => ({ default: () => null }));

const overview = {
  course: "Fizyka",
  title: "Fizyka",
  sources: {
    count: 2,
    recent: [
      { doc_id: "a", course: "Fizyka", slug: "a", title: "Optyka", source_file: "o.pdf", pages: 3, parser: "p", ingested_at: "x" },
    ],
    error: null,
  },
  chats: { recent: [{ title: "ruch", date: "2026-12-01", path: "p.md" }], error: null },
  cards: { total: 3, decks: { Kinematyka: 3 }, synced_at: "2026-12-20T10:00:00", error: null },
  deadlines: {
    next: [{ id: "1", title: "Kolokwium", course: "Fizyka", start: "2026-12-30", all_day: true, link: null, repo_link: null }],
    error: null,
  },
  repos: {
    entries: [{ repo: "me/projekt", url: "u", open_issues: 0, open_prs: 0, ci: "success" }],
    error: null,
  },
};

function renderHome() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <Home />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function answer(data: unknown, setup: unknown = [{ id: "vault", ok: true, detail: "" }, { id: "claude", ok: true, detail: "" }]) {
  apiGet.mockImplementation((path: string) =>
    Promise.resolve(path.startsWith("/overview") ? data : setup),
  );
}

beforeEach(() => vi.resetAllMocks());

describe("Home", () => {
  it("renders every panel with its data and the chat shortcut", async () => {
    answer(overview);
    renderHome();
    const sources = await screen.findByRole("region", { name: "Sources" });
    expect(within(sources).getByText("Optyka")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Chats" })).getByText(/ruch/)).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Cards" })).getByText("3 cards")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Deadlines" })).getByText(/Kolokwium/)).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Repos" })).getByText(/me\/projekt/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ask about this course" })).toHaveAttribute("href", "/chat");
    expect(screen.queryByText(/Finish setup/)).toBeNull();
  });

  it("shows an error for one failing part and renders the rest", async () => {
    answer({ ...overview, deadlines: { next: [], error: "reauthorize" } });
    renderHome();
    const deadlines = await screen.findByRole("region", { name: "Deadlines" });
    expect(within(deadlines).getByRole("alert")).toHaveTextContent("reauthorize");
    expect(within(screen.getByRole("region", { name: "Cards" })).getByText("3 cards")).toBeInTheDocument();
  });

  it("shows the setup banner until vault and claude are ok", async () => {
    answer(overview, [{ id: "vault", ok: true, detail: "" }, { id: "claude", ok: false, detail: "" }]);
    renderHome();
    expect(await screen.findByText(/Finish setup: claude not ready/)).toBeInTheDocument();
  });
});
