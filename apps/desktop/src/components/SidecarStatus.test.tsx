import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import SidecarStatus from "./SidecarStatus";

const getSidecarInfo = vi.fn();
const restartSidecar = vi.fn();
const apiGet = vi.fn();

vi.mock("../lib/sidecar", () => ({
  getSidecarInfo: () => getSidecarInfo(),
  restartSidecar: () => restartSidecar(),
}));

vi.mock("../lib/api", () => ({
  api: { get: (...args: unknown[]) => apiGet(...args) },
}));

function renderStatus() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <SidecarStatus />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  restartSidecar.mockResolvedValue(undefined);
});

describe("SidecarStatus", () => {
  it("shows starting while the sidecar boots", async () => {
    getSidecarInfo.mockResolvedValue({ state: "starting" });
    renderStatus();
    expect(await screen.findByText("sidecar starting")).toBeInTheDocument();
  });

  it("shows ok when health answers", async () => {
    getSidecarInfo.mockResolvedValue({ state: "ready", port: 1, token: "t" });
    apiGet.mockResolvedValue({ status: "ok", version: "1" });
    renderStatus();
    expect(await screen.findByText("sidecar ok")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Restart" })).not.toBeInTheDocument();
  });

  it("shows failed with a restart button when health fails", async () => {
    getSidecarInfo.mockResolvedValue({ state: "ready", port: 1, token: "t" });
    apiGet.mockRejectedValue(new Error("down"));
    renderStatus();
    expect(await screen.findByText("sidecar failed")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Restart" }));
    expect(restartSidecar).toHaveBeenCalledTimes(1);
  });
});
