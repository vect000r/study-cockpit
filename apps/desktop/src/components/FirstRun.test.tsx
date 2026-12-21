import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import FirstRun from "./FirstRun";

const runBootstrap = vi.fn();
const restartSidecar = vi.fn();
let progress: (line: string) => void = () => {};

vi.mock("../lib/sidecar", () => ({
  runBootstrap: () => runBootstrap(),
  restartSidecar: () => restartSidecar(),
  onBootstrapProgress: (handler: (line: string) => void) => {
    progress = handler;
    return Promise.resolve(() => {});
  },
}));

function renderFirstRun(uv: boolean) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <FirstRun uv={uv} install="winget install --id=astral-sh.uv -e" />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  runBootstrap.mockResolvedValue(undefined);
  restartSidecar.mockResolvedValue(undefined);
});

describe("FirstRun", () => {
  it("shows the install command and a re-check button when uv is missing", async () => {
    renderFirstRun(false);
    expect(
      screen.getByText("winget install --id=astral-sh.uv -e"),
    ).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Check again" }));
    expect(restartSidecar).toHaveBeenCalledTimes(1);
    expect(runBootstrap).not.toHaveBeenCalled();
  });

  it("runs the setup and streams progress when uv is present", async () => {
    renderFirstRun(true);
    await userEvent.click(
      screen.getByRole("button", { name: "Install tools" }),
    );
    expect(runBootstrap).toHaveBeenCalledTimes(1);
    act(() => progress("Resolved 120 packages"));
    expect(await screen.findByRole("log")).toHaveTextContent(
      "Resolved 120 packages",
    );
  });
});
