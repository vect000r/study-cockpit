import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CourseProvider } from "../lib/course";
import Chat from "./Chat";

const apiGet = vi.fn();
const apiPost = vi.fn();
const streamChat = vi.fn();

vi.mock("../lib/api", () => ({
  ApiError: class extends Error {},
  api: {
    get: (...args: unknown[]) => apiGet(...args),
    post: (...args: unknown[]) => apiPost(...args),
  },
}));
vi.mock("../lib/sse", () => ({ streamChat: (...args: unknown[]) => streamChat(...args) }));

function renderChat(state?: { everything: boolean }) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[{ pathname: "/chat", state }]}>
        <CourseProvider>
          <Chat />
        </CourseProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  apiGet.mockResolvedValue({ search_everything: true });
});

describe("Chat", () => {
  it("sends on Enter, shows progress, then the verified answer", async () => {
    streamChat.mockImplementation(async (_body, onEvent) => {
      onEvent({ event: "progress", data: { kind: "started", chat_id: "abc" } });
      onEvent({
        event: "answer",
        data: {
          chat_id: "abc",
          result: {
            status: "answered",
            segments: [{ text: "Odpowiedź.", citations: [] }],
            dropped: [],
          },
        },
      });
    });
    renderChat();
    await waitFor(() => expect(screen.getByLabelText(/Search everything/)).toBeChecked());
    await userEvent.type(screen.getByLabelText("Question"), "Co to?{Enter}");
    expect(await screen.findByText(/Odpowiedź/)).toBeInTheDocument();
    expect(streamChat.mock.calls[0][0]).toMatchObject({ message: "Co to?", search_everything: true });
  });

  it("keeps Shift+Enter as a new line and shows error states", async () => {
    streamChat.mockImplementation(async (_body, onEvent) => {
      onEvent({ event: "error", data: { code: "rate_limited" } });
    });
    renderChat();
    await waitFor(() => expect(screen.getByLabelText(/Search everything/)).toBeChecked());
    const box = screen.getByLabelText("Question");
    await userEvent.type(box, "a{Shift>}{Enter}{/Shift}b");
    expect(box).toHaveValue("a\nb");
    await userEvent.type(box, "{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many runs this hour.");
  });

  it("cancel calls the api while a run is open", async () => {
    streamChat.mockImplementation(async (_body, onEvent, signal: AbortSignal) => {
      onEvent({ event: "progress", data: { kind: "started", chat_id: "abc" } });
      await new Promise((resolve) => signal.addEventListener("abort", resolve));
    });
    apiPost.mockResolvedValue({ cancelled: true });
    renderChat();
    await waitFor(() => expect(screen.getByLabelText(/Search everything/)).toBeChecked());
    await userEvent.type(screen.getByLabelText("Question"), "Co?{Enter}");
    await userEvent.click(await screen.findByRole("button", { name: "Cancel" }));
    expect(apiPost.mock.calls[0][0]).toBe("/chat/abc/cancel");
  });

  it("starts with the course scope when opened from the home shortcut", async () => {
    renderChat({ everything: false });
    await waitFor(() => expect(apiGet).toHaveBeenCalled());
    expect(screen.getByLabelText(/Search everything/)).not.toBeChecked();
  });
});
