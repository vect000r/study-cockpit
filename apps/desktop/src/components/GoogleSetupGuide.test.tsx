import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../lib/api";
import GoogleSetupGuide from "./GoogleSetupGuide";

const apiPost = vi.fn();

vi.mock("../lib/api", () => ({
  ApiError: class extends Error {
    code = "invalid_client_id";
  },
  api: { post: (...args: unknown[]) => apiPost(...args) },
}));

const status = {
  client_set: true,
  connected: false,
  connecting: false,
  error: null,
  scopes: [],
  can_write: false,
  can_read: false,
};

function renderIt(onSaved = vi.fn()) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <GoogleSetupGuide onSaved={onSaved} />
    </QueryClientProvider>,
  );
  return onSaved;
}

beforeEach(() => vi.resetAllMocks());

describe("GoogleSetupGuide", () => {
  it("lists the steps and keeps save disabled until both values are filled", async () => {
    renderIt();
    expect(screen.getAllByRole("listitem")).toHaveLength(5);
    expect(screen.getByRole("button", { name: "Save client" })).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Client ID"), "x");
    expect(screen.getByRole("button", { name: "Save client" })).toBeDisabled();
  });

  it("saves the client and clears the secret field", async () => {
    apiPost.mockResolvedValue(status);
    const onSaved = renderIt();
    await userEvent.type(
      screen.getByLabelText("Client ID"),
      "id.apps.googleusercontent.com",
    );
    const secret = screen.getByLabelText("Client secret");
    await userEvent.type(secret, "shh");
    await userEvent.click(screen.getByRole("button", { name: "Save client" }));
    expect(apiPost.mock.calls[0].slice(0, 2)).toEqual([
      "/google/client",
      { client_id: "id.apps.googleusercontent.com", client_secret: "shh" },
    ]);
    expect(await vi.waitFor(() => onSaved.mock.calls.length)).toBe(1);
    expect(secret).toHaveValue("");
  });

  it("shows the error code", async () => {
    apiPost.mockRejectedValue(new ApiError(422, "invalid_client_id"));
    renderIt();
    await userEvent.type(screen.getByLabelText("Client ID"), "x");
    await userEvent.type(screen.getByLabelText("Client secret"), "y");
    await userEvent.click(screen.getByRole("button", { name: "Save client" }));
    expect(
      await screen.findByText("Could not save: invalid_client_id"),
    ).toBeInTheDocument();
  });
});
