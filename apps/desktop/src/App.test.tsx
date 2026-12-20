import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { appRoutes } from "./routes";

function renderApp(initialPath = "/") {
  const router = createMemoryRouter(appRoutes, { initialEntries: [initialPath] });
  render(<RouterProvider router={router} />);
}

describe("App shell", () => {
  it("renders six sidebar links", () => {
    renderApp();
    const links = screen.getAllByRole("link");
    expect(links.map((link) => link.textContent)).toEqual([
      "Home",
      "Chat",
      "Cards",
      "Deadlines",
      "Repos",
      "Settings",
    ]);
  });

  it("shows the Home page first and marks it current", () => {
    renderApp();
    expect(screen.getByRole("heading", { level: 1, name: "Home" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Home" })).toHaveAttribute("aria-current", "page");
  });

  it.each(["Chat", "Cards", "Deadlines", "Repos", "Settings"])(
    "navigates to %s when its link is clicked",
    async (label) => {
      const user = userEvent.setup();
      renderApp();
      await user.click(screen.getByRole("link", { name: label }));
      expect(screen.getByRole("heading", { level: 1, name: label })).toBeInTheDocument();
      expect(screen.getByRole("link", { name: label })).toHaveAttribute("aria-current", "page");
    },
  );

  it("is reachable with the keyboard", async () => {
    const user = userEvent.setup();
    renderApp();
    await user.tab();
    expect(screen.getByRole("link", { name: "Home" })).toHaveFocus();
    await user.tab();
    await user.keyboard("{Enter}");
    expect(screen.getByRole("heading", { level: 1, name: "Chat" })).toBeInTheDocument();
  });

  it("shows a course picker placeholder in the header", () => {
    renderApp();
    expect(screen.getByRole("combobox", { name: "Course" })).toBeDisabled();
  });
});
