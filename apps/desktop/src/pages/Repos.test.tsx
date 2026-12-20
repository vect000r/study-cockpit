import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../lib/api";
import Repos from "./Repos";

const apiGet = vi.fn();
const apiPost = vi.fn();
const apiDelete = vi.fn();
const openUrl = vi.fn();

vi.mock("../lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../lib/api")>()),
  api: {
    get: (...args: unknown[]) => apiGet(...args),
    post: (...args: unknown[]) => apiPost(...args),
    delete: (...args: unknown[]) => apiDelete(...args),
  },
}));
vi.mock("../lib/course", () => ({
  useCourse: () => ({ course: "Fizyka", setCourse: vi.fn() }),
}));
vi.mock("@tauri-apps/plugin-opener", () => ({
  openUrl: (...args: unknown[]) => openUrl(...args),
}));

const linkedRepo = {
  repo: "me/fizyka-projekt",
  url: "https://github.com/me/fizyka-projekt",
  default_branch: "main",
  last_commit: {
    sha: "abcdef0",
    message: "Fix the plot",
    date: "2026-04-02T10:00:00Z",
  },
  open_issues: 2,
  open_prs: 1,
  ci: "failure",
  deadline: { title: "Report fizyka-projekt", days_left: 4 },
  error: null,
};

const mine = [
  {
    repo: "me/fizyka-lab",
    description: "Labs",
    is_private: false,
    is_archived: true,
    updated_at: "2026-04-01T00:00:00Z",
    url: "u1",
    suggested: true,
  },
  {
    repo: "me/alpha",
    description: null,
    is_private: true,
    is_archived: false,
    updated_at: "2026-05-01T00:00:00Z",
    url: "u2",
    suggested: false,
  },
];

function answer(path: string, entries: unknown[] = [linkedRepo]) {
  if (path.startsWith("/repos/mine")) return Promise.resolve(mine);
  if (path.startsWith("/repos")) return Promise.resolve(entries);
  return Promise.resolve([]);
}

function renderRepos() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Repos />
    </QueryClientProvider>,
  );
}

beforeEach(() => vi.resetAllMocks());

describe("Repos", () => {
  it("shows every field of a linked repo and opens the link in the browser", async () => {
    apiGet.mockImplementation((path: string) => answer(path));
    renderRepos();
    const link = await screen.findByRole("link", { name: "me/fizyka-projekt" });
    expect(
      screen.getByText(/abcdef0 Fix the plot \(2026-04-02\)/),
    ).toBeTruthy();
    expect(screen.getByText("2 open issues, 1 open PRs")).toBeTruthy();
    expect(screen.getByText("CI failing")).toBeTruthy();
    expect(screen.getByText("Report fizyka-projekt: 4 days left")).toBeTruthy();
    await userEvent.click(link);
    expect(openUrl).toHaveBeenCalledWith(
      "https://github.com/me/fizyka-projekt",
    );
  });

  it("shows the empty state", async () => {
    apiGet.mockImplementation((path: string) => answer(path, []));
    renderRepos();
    expect(await screen.findByText(/No repositories linked/)).toBeTruthy();
  });

  it("shows the gh hint from the setup checks", async () => {
    apiGet.mockImplementation((path: string) =>
      path.startsWith("/setup")
        ? Promise.resolve([
            { id: "gh", ok: false, detail: "x", hint: "Sign in to gh" },
          ])
        : answer(path, [{ ...linkedRepo, error: "gh_auth" }]),
    );
    renderRepos();
    expect((await screen.findAllByRole("alert"))[0].textContent).toBe(
      "Sign in to gh",
    );
  });

  it("unlinks only after confirmation", async () => {
    apiGet.mockImplementation((path: string) => answer(path));
    apiDelete.mockResolvedValue({});
    renderRepos();
    await userEvent.click(
      await screen.findByRole("button", { name: "Unlink" }),
    );
    expect(apiDelete).not.toHaveBeenCalled();
    await userEvent.click(
      screen.getByRole("button", { name: "Confirm unlink" }),
    );
    expect(apiDelete.mock.calls[0][0]).toBe(
      "/repos/link?course=Fizyka&repo=me%2Ffizyka-projekt",
    );
  });

  it("refreshes past the cache", async () => {
    apiGet.mockImplementation((path: string) => answer(path));
    renderRepos();
    await screen.findByRole("link", { name: "me/fizyka-projekt" });
    await userEvent.click(screen.getByRole("button", { name: "Refresh" }));
    expect(
      apiGet.mock.calls.some((call) =>
        String(call[0]).endsWith("&refresh=true"),
      ),
    ).toBe(true);
  });

  it("lists suggested repos first with badges, filters, and links on click", async () => {
    apiGet.mockImplementation((path: string) => answer(path));
    apiPost.mockResolvedValue({});
    renderRepos();
    await userEvent.click(
      await screen.findByRole("button", { name: "Link a repository" }),
    );
    const dialog = await screen.findByRole("dialog", {
      name: "Link a repository",
    });
    const names = (await within(dialog).findAllByRole("listitem")).map(
      (item) => within(item).getAllByRole("button")[0].textContent,
    );
    expect(names).toEqual(["me/fizyka-lab", "me/alpha"]);
    expect(within(dialog).getByText("suggested")).toBeTruthy();
    expect(within(dialog).getByText("archived")).toBeTruthy();
    expect(within(dialog).getByText("private")).toBeTruthy();
    await userEvent.type(
      within(dialog).getByLabelText("Search your repositories"),
      "alp",
    );
    expect(
      within(dialog).queryByRole("button", { name: "me/fizyka-lab" }),
    ).toBeNull();
    await userEvent.click(
      within(dialog).getByRole("button", { name: "me/alpha" }),
    );
    expect(apiPost.mock.calls[0].slice(0, 2)).toEqual([
      "/repos/link",
      { course: "Fizyka", repo: "me/alpha" },
    ]);
  });

  it("validates the manual owner/name input", async () => {
    apiGet.mockImplementation((path: string) => answer(path));
    apiPost.mockResolvedValue({});
    renderRepos();
    await userEvent.click(
      await screen.findByRole("button", { name: "Link a repository" }),
    );
    const input = await screen.findByLabelText("Or enter owner/name");
    await userEvent.type(input, "not a repo");
    expect(screen.getByText("Use the form owner/name.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Link" })).toBeDisabled();
    await userEvent.clear(input);
    await userEvent.type(input, "me/two");
    await userEvent.click(screen.getByRole("button", { name: "Link" }));
    expect(apiPost.mock.calls[0].slice(0, 2)).toEqual([
      "/repos/link",
      { course: "Fizyka", repo: "me/two" },
    ]);
  });

  it("shows the hint in the picker when gh is signed out", async () => {
    apiGet.mockImplementation((path: string) =>
      path.startsWith("/repos/mine")
        ? Promise.reject(new ApiError(503, "gh_auth"))
        : path.startsWith("/setup")
          ? Promise.resolve([
              { id: "gh", ok: false, detail: "x", hint: "Sign in to gh" },
            ])
          : answer(path),
    );
    renderRepos();
    await userEvent.click(
      await screen.findByRole("button", { name: "Link a repository" }),
    );
    const dialog = await screen.findByRole("dialog", {
      name: "Link a repository",
    });
    expect((await within(dialog).findByRole("alert")).textContent).toBe(
      "Sign in to gh",
    );
  });

  it("falls back to no CI for an unknown conclusion", async () => {
    apiGet.mockImplementation(
      (path: string, schema: { parse: (v: unknown) => unknown }) =>
        Promise.resolve(
          schema.parse(
            path.startsWith("/repos")
              ? [{ ...linkedRepo, ci: "cancelled" }]
              : [],
          ),
        ),
    );
    renderRepos();
    expect(await screen.findByText("No CI")).toBeTruthy();
  });

  it("says when refresh or unlink fails", async () => {
    apiGet.mockImplementation((path: string) =>
      path.includes("refresh=true")
        ? Promise.reject(new Error("x"))
        : answer(path),
    );
    apiDelete.mockRejectedValue(new Error("x"));
    renderRepos();
    await screen.findByRole("link", { name: "me/fizyka-projekt" });
    await userEvent.click(screen.getByRole("button", { name: "Refresh" }));
    expect(
      await screen.findByText("Could not refresh the repositories."),
    ).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Unlink" }));
    await userEvent.click(
      screen.getByRole("button", { name: "Confirm unlink" }),
    );
    expect(
      await screen.findByText("Could not unlink the repository."),
    ).toBeTruthy();
  });

  it("shows why linking failed", async () => {
    apiGet.mockImplementation((path: string) => answer(path));
    apiPost.mockRejectedValue(new ApiError(422, "Invalid repository name"));
    renderRepos();
    await userEvent.click(
      await screen.findByRole("button", { name: "Link a repository" }),
    );
    await userEvent.click(
      await screen.findByRole("button", { name: "me/alpha" }),
    );
    expect(
      await screen.findByText(
        "Could not link the repository: that is not a valid owner/name.",
      ),
    ).toBeTruthy();
  });
});
