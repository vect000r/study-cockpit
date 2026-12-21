import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../lib/api";
import CalendarPicker from "./CalendarPicker";

const apiGet = vi.fn();
const apiPut = vi.fn();
const apiPost = vi.fn();

vi.mock("../lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../lib/api")>()),
  api: {
    get: (...args: unknown[]) => apiGet(...args),
    put: (...args: unknown[]) => apiPut(...args),
    post: (...args: unknown[]) => apiPost(...args),
  },
}));

const items = [
  { id: "me", summary: "Me", color: "#112233", primary: true, selected: true },
  { id: "uni", summary: "University", color: null, primary: false, selected: false },
];

function renderIt() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <CalendarPicker />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
});

describe("CalendarPicker", () => {
  it("lists calendars with the saved ones ticked", async () => {
    apiGet.mockResolvedValue(items);
    renderIt();
    expect(await screen.findByRole("checkbox", { name: /Me/ })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: /University/ })).not.toBeChecked();
  });

  it("saves the new selection when a box is ticked", async () => {
    apiGet.mockResolvedValue(items);
    apiPut.mockResolvedValue(items.map((item) => ({ ...item, selected: true })));
    renderIt();
    await userEvent.click(await screen.findByRole("checkbox", { name: /University/ }));
    expect(apiPut.mock.calls[0].slice(0, 2)).toEqual([
      "/calendars/selection",
      { ids: ["me", "uni"] },
    ]);
    expect(await screen.findByRole("checkbox", { name: /University/ })).toBeChecked();
  });

  it("offers to reconnect when read access is missing", async () => {
    apiGet.mockRejectedValue(new ApiError(409, "scope_missing"));
    apiPost.mockResolvedValue({ auth_url: "https://accounts.google.com/x" });
    renderIt();
    await userEvent.click(await screen.findByRole("button", { name: "Reconnect Google" }));
    expect(apiPost.mock.calls[0][0]).toBe("/google/connect");
  });
});
