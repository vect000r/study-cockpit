import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Job } from "../lib/schemas";
import JobList from "./JobList";

let emit: (job: Job) => void = () => undefined;

vi.mock("../lib/events", () => ({
  streamJobs: (onJob: (job: Job) => void) => {
    emit = onJob;
    return new Promise<void>(() => undefined);
  },
}));

function job(overrides: Partial<Job>): Job {
  return {
    id: "1",
    course: "algebra",
    file_name: "notes.pdf",
    state: "queued",
    error_code: null,
    doc_id: null,
    ...overrides,
  };
}

beforeEach(() => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <JobList course="algebra" />
    </QueryClientProvider>,
  );
});

describe("JobList", () => {
  it("shows jobs moving from queued to done", async () => {
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
    act(() => emit(job({})));
    expect(await screen.findByText("queued")).toBeInTheDocument();
    act(() => emit(job({ state: "running" })));
    expect(await screen.findByText("running")).toBeInTheDocument();
    act(() => emit(job({ state: "done", doc_id: "d" })));
    expect(await screen.findByText("done")).toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
  });

  it("shows a plain message for a failed job", async () => {
    act(() => emit(job({ id: "2", file_name: "big.pdf", state: "failed", error_code: "too_large" })));
    expect(await screen.findByText("failed: file is too large")).toBeInTheDocument();
  });

  it("hides jobs of other courses", async () => {
    act(() => emit(job({ id: "3", course: "physics", file_name: "other.pdf" })));
    act(() => emit(job({ id: "4", file_name: "mine.pdf" })));
    expect(await screen.findByText("mine.pdf")).toBeInTheDocument();
    expect(screen.queryByText("other.pdf")).not.toBeInTheDocument();
  });
});
