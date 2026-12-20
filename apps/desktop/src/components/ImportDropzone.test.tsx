import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import ImportDropzone from "./ImportDropzone";

const apiPost = vi.fn();
const pickFiles = vi.fn();
let dragHandler: (event: { payload: unknown }) => void = () => undefined;

vi.mock("../lib/api", () => ({ api: { post: (...args: unknown[]) => apiPost(...args) } }));
vi.mock("@tauri-apps/plugin-dialog", () => ({ open: (...args: unknown[]) => pickFiles(...args) }));
vi.mock("@tauri-apps/api/webview", () => ({
  getCurrentWebview: () => ({
    onDragDropEvent: (handler: typeof dragHandler) => {
      dragHandler = handler;
      return Promise.resolve(() => undefined);
    },
  }),
}));

function renderZone(course = "algebra") {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ImportDropzone course={course} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  apiPost.mockResolvedValue({ job_ids: ["a"] });
});

describe("ImportDropzone", () => {
  it("sends dropped paths and the OCR flag", async () => {
    renderZone();
    await userEvent.click(screen.getByRole("checkbox", { name: /OCR/ }));
    await act(async () => {
      dragHandler({ payload: { type: "drop", paths: ["/a/notes.PDF", "/a/photo.png", "/a/b.md"] } });
    });
    expect(apiPost.mock.calls[0].slice(0, 2)).toEqual([
      "/ingest",
      { course: "algebra", paths: ["/a/notes.PDF", "/a/b.md"], ocr: true },
    ]);
  });

  it("sends the files chosen in the picker", async () => {
    pickFiles.mockResolvedValue(["/a/one.pdf", "/a/two.docx"]);
    renderZone();
    await userEvent.click(screen.getByRole("button", { name: "Choose files" }));
    expect(pickFiles.mock.calls[0][0]).toMatchObject({ multiple: true });
    expect(apiPost.mock.calls[0][1]).toEqual({
      course: "algebra",
      paths: ["/a/one.pdf", "/a/two.docx"],
      ocr: false,
    });
  });

  it("is disabled until a course is chosen", () => {
    renderZone("");
    expect(screen.getByRole("button", { name: "Choose files" })).toBeDisabled();
    expect(apiPost).not.toHaveBeenCalled();
  });
});
