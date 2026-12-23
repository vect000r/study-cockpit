import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { appRoutes } from "./routes";

vi.mock("./lib/sidecar", () => ({
  getSidecarInfo: () => Promise.resolve({ state: "starting" }),
  restartSidecar: () => Promise.resolve(),
}));

function renderApp(initialPath = "/") {
  const router = createMemoryRouter(appRoutes, { initialEntries: [initialPath] });
  const client = new QueryClient();
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
}

describe("App shell", () => {
  it("renders seven navigation links", () => {
    renderApp();
    const links = screen.getAllByRole("link");
    expect(links.map((link) => link.textContent)).toEqual([
      "Today",
      "Sources",
      "Ask",
      "Cards",
      "Deadlines",
      "Repos",
      "Settings",
    ]);
  });

  it("shows the Today page first and marks it current", () => {
    renderApp();
    expect(screen.getByRole("heading", { level: 1, name: "Today" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Today" })).toHaveAttribute("aria-current", "page");
  });

  it.each(["Sources", "Ask", "Cards", "Deadlines", "Repos", "Settings"])(
    "navigates to %s when its link is clicked",
    async (label) => {
      const user = userEvent.setup();
      renderApp();
      await user.click(screen.getByRole("link", { name: label }));
      expect(await screen.findByRole("heading", { level: 1, name: label }, { timeout: 5000 })).toBeInTheDocument();
      expect(screen.getByRole("link", { name: label })).toHaveAttribute("aria-current", "page");
    },
  );

  it("is reachable with the keyboard", async () => {
    const user = userEvent.setup();
    renderApp();
    await user.tab();
    expect(screen.getByRole("button", { name: "New course" })).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("link", { name: "Today" })).toHaveFocus();
    await user.tab();
    await user.keyboard("{Enter}");
    expect(await screen.findByRole("heading", { level: 1, name: "Sources" }, { timeout: 5000 })).toBeInTheDocument();
  });

  it("shows a course placeholder and a new course button in the top bar", () => {
    renderApp();
    expect(screen.getByText("No courses yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "New course" })).toBeInTheDocument();
  });
});
