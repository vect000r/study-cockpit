import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import ModelModeSettings from "./ModelModeSettings";

const apiGet = vi.fn();
const apiPut = vi.fn();
const apiPost = vi.fn();
const apiDelete = vi.fn();

vi.mock("../lib/api", () => ({
  ApiError: class extends Error {
    code = "keychain_unavailable";
  },
  api: {
    get: (...args: unknown[]) => apiGet(...args),
    put: (...args: unknown[]) => apiPut(...args),
    post: (...args: unknown[]) => apiPost(...args),
    delete: (...args: unknown[]) => apiDelete(...args),
  },
}));

function renderIt() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ModelModeSettings />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  apiGet.mockResolvedValue({ mode: "plan", key_set: false });
});

describe("ModelModeSettings", () => {
  it("shows both modes with a plain line and switches the mode", async () => {
    apiPut.mockResolvedValue({ mode: "api_key", key_set: false });
    renderIt();
    expect(await screen.findByText("Uses your Claude plan limits")).toBeInTheDocument();
    expect(screen.getByText("Billed to your API key")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: /API key/ }));
    expect(apiPut.mock.calls[0].slice(0, 2)).toEqual(["/llm/mode", { mode: "api_key" }]);
  });

  it("keeps the key field masked, write-only and clears it after saving", async () => {
    apiPut.mockResolvedValue({ mode: "plan", key_set: true });
    renderIt();
    const field = await screen.findByLabelText("API key", { selector: "input[type=password]" });
    expect(screen.getByRole("button", { name: "Save key" })).toBeDisabled();
    await userEvent.type(field, "sk-ant-secret");
    await userEvent.click(screen.getByRole("button", { name: "Save key" }));
    expect(apiPut.mock.calls[0].slice(0, 2)).toEqual(["/llm/api-key", { key: "sk-ant-secret" }]);
    expect(field).toHaveValue("");
    expect(screen.queryByText("sk-ant-secret")).not.toBeInTheDocument();
  });

  it("removes a saved key", async () => {
    apiGet.mockResolvedValue({ mode: "api_key", key_set: true });
    apiDelete.mockResolvedValue({ mode: "api_key", key_set: false });
    renderIt();
    await userEvent.click(await screen.findByRole("button", { name: "Remove key" }));
    expect(apiDelete.mock.calls[0][0]).toBe("/llm/api-key");
  });

  it("shows the test result or the error code", async () => {
    apiPost.mockResolvedValueOnce({ ok: true, code: null });
    apiPost.mockResolvedValueOnce({ ok: false, code: "api_key_missing" });
    renderIt();
    await userEvent.click(await screen.findByRole("button", { name: "Test" }));
    expect(await screen.findByText("Test passed")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Test" }));
    expect(await screen.findByText("Test failed: api_key_missing")).toBeInTheDocument();
  });

  it("disables Test while a test runs", async () => {
    let finish: (value: { ok: boolean; code: null }) => void = () => {};
    apiPost.mockReturnValueOnce(new Promise((resolve) => (finish = resolve)));
    renderIt();
    await userEvent.click(await screen.findByRole("button", { name: "Test" }));
    expect(screen.getByRole("button", { name: "Test" })).toBeDisabled();
    finish({ ok: true, code: null });
    expect(await screen.findByText("Test passed")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Test" })).toBeEnabled();
  });
});
