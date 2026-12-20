import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import Settings from "./Settings";

const apiGet = vi.fn();
const apiPut = vi.fn();
const pickFolder = vi.fn();

vi.mock("../lib/api", () => ({
  api: {
    get: (...args: unknown[]) => apiGet(...args),
    put: (...args: unknown[]) => apiPut(...args),
  },
}));

vi.mock("@tauri-apps/plugin-dialog", () => ({
  open: (...args: unknown[]) => pickFolder(...args),
}));

const config = {
  vault_path: null,
  courses_dir: "Courses",
  embedding_model: "Qwen/Qwen3-Embedding-0.6B",
  search_everything: false,
  llm_mode: "plan",
};

const checks = [
  { id: "vault", ok: true, detail: "Vault is readable" },
  {
    id: "claude",
    ok: false,
    detail: "claude was not found on PATH",
    hint: "Install Claude Code, run `claude` once and sign in",
  },
  { id: "anki", ok: true, detail: "AnkiConnect version 6" },
];

function answer(path: string) {
  return path === "/config" ? Promise.resolve(config) : Promise.resolve(checks);
}

function renderSettings() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Settings />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  apiGet.mockImplementation(answer);
  apiPut.mockImplementation((_path: string, body: unknown) => Promise.resolve(body));
});

describe("Settings page", () => {
  it("shows the config and the embedding model as a label", async () => {
    renderSettings();
    expect(await screen.findByText("Qwen/Qwen3-Embedding-0.6B")).toBeInTheDocument();
    expect(screen.getByText("Not selected")).toBeInTheDocument();
    expect(screen.getByText("Courses")).toBeInTheDocument();
  });

  it("renders ready and missing checks with the hint", async () => {
    renderSettings();
    expect(
      await screen.findByText("Install Claude Code, run `claude` once and sign in"),
    ).toBeInTheDocument();
    expect(screen.getAllByText("Ready")).toHaveLength(2);
    expect(screen.getAllByText("Needs attention")).toHaveLength(1);
  });

  it("re-runs the checks when asked", async () => {
    renderSettings();
    await screen.findByText("Claude Code");
    const before = apiGet.mock.calls.filter((call) => call[0] === "/setup/status").length;
    await userEvent.click(screen.getByRole("button", { name: "Re-check" }));
    const after = apiGet.mock.calls.filter((call) => call[0] === "/setup/status").length;
    expect(after).toBe(before + 1);
  });

  it("saves the folder chosen in the dialog", async () => {
    pickFolder.mockResolvedValue("/notes/vault");
    renderSettings();
    await userEvent.click(await screen.findByRole("button", { name: "Choose folder" }));
    expect(pickFolder).toHaveBeenCalledWith({ directory: true, multiple: false });
    expect(apiPut.mock.calls[0][1]).toEqual({ ...config, vault_path: "/notes/vault" });
  });

  it("saves the search everything default", async () => {
    renderSettings();
    await userEvent.click(await screen.findByRole("checkbox", { name: "Search everything by default" }));
    expect(apiPut.mock.calls[0][1]).toEqual({ ...config, search_everything: true });
  });
});
