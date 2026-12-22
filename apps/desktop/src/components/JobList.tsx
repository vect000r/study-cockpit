import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { streamJobs } from "../lib/events";
import type { Job } from "../lib/schemas";

const RECONNECT_MS = 2000;

const ERROR_TEXT: Record<string, string> = {
  timeout: "took too long",
  too_large: "file is too large",
  unsupported_type: "unsupported file type",
  ocr_unavailable: "OCR engine is not installed",
  conversion_failed: "could not read the file",
  no_result: "converter crashed",
  file_missing: "file not found",
  course_missing: "course not found",
  internal: "internal error",
  index_failed: "saved, but could not be added to search",
  no_text: "no text found (slides or scans made of images?)",
};

export function jobMessage(job: Job): string {
  if (job.state !== "failed") {
    return job.state;
  }
  return `failed: ${ERROR_TEXT[job.error_code ?? ""] ?? "import failed"}`;
}

export default function JobList({ course }: { course: string }) {
  const queryClient = useQueryClient();
  const [jobs, setJobs] = useState<Job[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    function receive(job: Job) {
      setJobs((current) =>
        current.some((entry) => entry.id === job.id)
          ? current.map((entry) => (entry.id === job.id ? job : entry))
          : [...current, job],
      );
      if (job.state === "done") {
        void queryClient.invalidateQueries({ queryKey: ["sources"] });
      }
    }
    async function run() {
      while (!controller.signal.aborted) {
        await streamJobs(receive, controller.signal).catch(() => undefined);
        await new Promise((resolve) => setTimeout(resolve, RECONNECT_MS));
      }
    }
    void run();
    return () => controller.abort();
  }, [queryClient]);

  const visible = jobs.filter((job) => job.course === course);
  if (visible.length === 0) {
    return null;
  }
  return (
    <ul className="job-list" aria-label="Import jobs">
      {visible.map((job) => (
        <li key={job.id} data-state={job.state}>
          <span>{job.file_name}</span>
          <span>{jobMessage(job)}</span>
        </li>
      ))}
    </ul>
  );
}
