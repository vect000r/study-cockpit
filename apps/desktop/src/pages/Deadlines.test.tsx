import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import Deadlines from "./Deadlines";

const apiGet = vi.fn();
const apiPost = vi.fn();
const apiPatch = vi.fn();
const apiDelete = vi.fn();
const openUrl = vi.fn();

vi.mock("../lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../lib/api")>()),
  api: {
    get: (...args: unknown[]) => apiGet(...args),
    post: (...args: unknown[]) => apiPost(...args),
    patch: (...args: unknown[]) => apiPatch(...args),
    delete: (...args: unknown[]) => apiDelete(...args),
  },
}));
vi.mock("../lib/course", () => ({
  useCourse: () => ({ course: "Physics", setCourse: vi.fn() }),
}));
vi.mock("@tauri-apps/plugin-opener", () => ({
  openUrl: (...args: unknown[]) => openUrl(...args),
}));

const connected = {
  client_set: true,
  connected: true,
  connecting: false,
  error: null,
  scopes: [],
  can_write: true,
  can_read: false,
};

function inDays(days: number): string {
  const date = new Date();
  date.setDate(date.getDate() + days);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

const row = {
  id: "e1",
  title: "Lab report",
  course: "Physics",
  start: inDays(30),
  all_day: true,
  link: "https://calendar.google.com/e1",
  repo_link: null,
};

function renderIt() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Deadlines />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  apiGet.mockImplementation((path: string) =>
    Promise.resolve(
      path.startsWith("/google") ? connected : path.startsWith("/calendars") ? [] : [row],
    ),
  );
});

describe("Deadlines page", () => {
  it("shows the setup guide when no Google client is stored", async () => {
    apiGet.mockResolvedValue({ ...connected, client_set: false, connected: false });
    renderIt();
    expect(await screen.findByRole("button", { name: "Save client" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add deadline" })).not.toBeInTheDocument();
  });

  it("lists grouped deadlines and opens the event", async () => {
    renderIt();
    expect(await screen.findByText("Lab report")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Later" })).toBeInTheDocument();
    expect(screen.getByText("30 days left")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Open in Google Calendar" }));
    expect(openUrl).toHaveBeenCalledWith("https://calendar.google.com/e1");
  });

  it("validates the dialog and posts a new deadline", async () => {
    apiPost.mockResolvedValue(row);
    renderIt();
    await userEvent.click(await screen.findByRole("button", { name: "Add deadline" }));
    const save = screen.getByRole("button", { name: "Save" });
    expect(save).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Title"), "Exam");
    expect(save).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Due"), "2030-05-01");
    expect(save).toBeEnabled();
    await userEvent.click(save);
    const [path, body] = apiPost.mock.calls[0];
    expect(path).toBe("/deadlines");
    expect(body).toMatchObject({
      title: "Exam",
      due: "2030-05-01",
      all_day: true,
      course: "Physics",
    });
  });

  it("edits and deletes a deadline", async () => {
    apiPatch.mockResolvedValue(row);
    apiDelete.mockResolvedValue(undefined);
    renderIt();
    await userEvent.click(await screen.findByRole("button", { name: "Edit" }));
    await userEvent.type(screen.getByLabelText("Title"), " 2");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(apiPatch.mock.calls[0].slice(0, 2)).toEqual([
      "/deadlines/e1",
      { title: "Lab report 2", due: row.start, all_day: true },
    ]);
    await userEvent.click(await screen.findByRole("button", { name: "Delete" }));
    expect(apiDelete.mock.calls[0][0]).toBe("/deadlines/e1");
  });

  it("shows external rows read-only with calendar name and badge", async () => {
    const external = {
      ...row,
      id: "ext:x1",
      title: "Kolokwium",
      course: null,
      calendar: "University",
      source: "external",
      read_only: true,
    };
    apiGet.mockImplementation((path: string) =>
      Promise.resolve(
        path.startsWith("/google") ? connected : path.startsWith("/calendars") ? [] : [external],
      ),
    );
    renderIt();
    expect(await screen.findByText("Kolokwium")).toBeInTheDocument();
    expect(screen.getByText("University")).toBeInTheDocument();
    expect(screen.getByText("external")).toBeInTheDocument();
    expect(screen.getByText("Other")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
  });
});
