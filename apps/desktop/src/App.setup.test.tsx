import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { appRoutes } from "./routes";

const infos = vi.hoisted(() => ({
  current: { state: "setup", uv: false, install: "install-uv" } as object,
}));

vi.mock("./lib/sidecar", () => ({
  getSidecarInfo: () => Promise.resolve(infos.current),
  restartSidecar: () => Promise.resolve(),
  runBootstrap: () => Promise.resolve(),
  onBootstrapProgress: () => Promise.resolve(() => {}),
}));

describe("App first run", () => {
  it("replaces the shell with the first-run screen while setup is needed", async () => {
    const router = createMemoryRouter(appRoutes, { initialEntries: ["/"] });
    render(
      <QueryClientProvider client={new QueryClient()}>
        <RouterProvider router={router} />
      </QueryClientProvider>,
    );
    expect(
      await screen.findByRole("heading", { name: "Set up Study Cockpit" }),
    ).toBeInTheDocument();
    expect(screen.getByText("install-uv")).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "Chat" }),
    ).not.toBeInTheDocument();
  });

  it("keeps the first-run screen while the setup runs and shows a failure", async () => {
    infos.current = { state: "setup", uv: true, install: "install-uv" };
    const client = new QueryClient();
    const router = createMemoryRouter(appRoutes, { initialEntries: ["/"] });
    render(
      <QueryClientProvider client={client}>
        <RouterProvider router={router} />
      </QueryClientProvider>,
    );
    expect(
      await screen.findByRole("heading", { name: "Set up Study Cockpit" }),
    ).toBeInTheDocument();
    infos.current = { state: "starting" };
    await act(() => client.invalidateQueries({ queryKey: ["sidecar-info"] }));
    expect(
      screen.getByRole("heading", { name: "Set up Study Cockpit" }),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Install tools" }),
      ).toBeDisabled(),
    );
    infos.current = { state: "failed", message: "uv sync exited with 1" };
    await act(() => client.invalidateQueries({ queryKey: ["sidecar-info"] }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "uv sync exited with 1",
    );
    expect(
      screen.queryByRole("link", { name: "Chat" }),
    ).not.toBeInTheDocument();
  });
});
