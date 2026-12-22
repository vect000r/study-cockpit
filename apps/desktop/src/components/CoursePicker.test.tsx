import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CourseProvider } from "../lib/course";
import CoursePicker from "./CoursePicker";

const apiGet = vi.fn();
const apiPost = vi.fn();

vi.mock("../lib/api", () => ({
  api: {
    get: (...args: unknown[]) => apiGet(...args),
    post: (...args: unknown[]) => apiPost(...args),
  },
}));

const algebra = { name: "algebra", title: "Algebra", repos: [] };

function renderPicker() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <CourseProvider>
        <CoursePicker />
      </CourseProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
});

describe("CoursePicker", () => {
  it("lists the courses from the sidecar", async () => {
    apiGet.mockResolvedValue([algebra]);
    renderPicker();
    expect(await screen.findByRole("radio", { name: "Algebra" })).toBeInTheDocument();
    expect(screen.getByRole("radiogroup", { name: "Course" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Algebra" })).toHaveAttribute("aria-checked", "true");
  });

  it("shows a placeholder while no courses can be loaded", async () => {
    apiGet.mockRejectedValue(new Error("no vault"));
    renderPicker();
    expect(await screen.findByText("No courses yet")).toBeInTheDocument();
    expect(screen.queryByRole("radiogroup")).not.toBeInTheDocument();
  });

  it("creates a course from the dialog and selects it", async () => {
    const created = { name: "physics", title: "Physics", repos: [] };
    apiGet.mockResolvedValueOnce([algebra]).mockResolvedValue([algebra, created]);
    apiPost.mockResolvedValue(created);
    renderPicker();
    await screen.findByRole("radio", { name: "Algebra" });
    await userEvent.click(screen.getByRole("button", { name: "New course" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Course name" }), "Physics");
    await userEvent.click(screen.getByRole("button", { name: "Create" }));
    expect(apiPost.mock.calls[0].slice(0, 2)).toEqual(["/courses", { name: "Physics" }]);
    expect(await screen.findByRole("radio", { name: "Physics" })).toHaveAttribute("aria-checked", "true");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
