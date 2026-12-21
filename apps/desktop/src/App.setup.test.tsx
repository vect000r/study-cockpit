import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { appRoutes } from "./routes";

vi.mock("./lib/sidecar", () => ({
  getSidecarInfo: () =>
    Promise.resolve({ state: "setup", uv: false, install: "install-uv" }),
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
});
