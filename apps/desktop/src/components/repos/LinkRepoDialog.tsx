import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { ApiError, api } from "../../lib/api";
import { courseSchema, mineEntriesSchema, REPO_NAME } from "../../lib/schemas";

interface Props {
  course: string;
  linked: string[];
  ghHint: string;
  onClose: () => void;
}

const LINK_REASONS: Record<string, string> = {
  "Invalid repository name": "that is not a valid owner/name.",
  "Unknown course": "the course no longer exists.",
  "Vault is not configured": "no vault is selected.",
};

function linkReason(error: unknown): string {
  return error instanceof ApiError
    ? (LINK_REASONS[error.code] ?? `the app answered ${error.code}.`)
    : "the app did not answer.";
}

export default function LinkRepoDialog({
  course,
  linked,
  ghHint,
  onClose,
}: Props) {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [manual, setManual] = useState("");
  const mine = useQuery({
    queryKey: ["repos-mine", course],
    queryFn: () =>
      api.get(
        `/repos/mine?course=${encodeURIComponent(course)}`,
        mineEntriesSchema,
      ),
    retry: false,
  });
  const link = useMutation({
    mutationFn: (repo: string) =>
      api.post("/repos/link", { course, repo }, courseSchema),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["repos", course] });
      await queryClient.invalidateQueries({ queryKey: ["courses"] });
      onClose();
    },
  });
  const needle = search.trim().toLowerCase();
  const visible = (mine.data ?? []).filter(
    (entry) =>
      needle === "" ||
      entry.repo.toLowerCase().includes(needle) ||
      (entry.description ?? "").toLowerCase().includes(needle),
  );
  const manualInvalid = manual !== "" && !REPO_NAME.test(manual.trim());
  const ghProblem =
    mine.error instanceof ApiError &&
    ["gh_missing", "gh_auth"].includes(mine.error.code);

  function submitManual(event: FormEvent) {
    event.preventDefault();
    if (REPO_NAME.test(manual.trim())) {
      link.mutate(manual.trim());
    }
  }

  return (
    <div role="dialog" aria-label="Link a repository">
      <label>
        <span>Search your repositories</span>
        <input
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      </label>
      {mine.isPending && <p role="status">Loading your repositories…</p>}
      {ghProblem && <p role="alert">{ghHint}</p>}
      {mine.isError && !ghProblem && (
        <p role="alert">Could not list your repositories.</p>
      )}
      <ul className="repo-picker">
        {visible.map((entry) => (
          <li key={entry.repo}>
            <button
              type="button"
              disabled={linked.includes(entry.repo) || link.isPending}
              onClick={() => link.mutate(entry.repo)}
            >
              {entry.repo}
            </button>
            {entry.suggested && <span className="badge">suggested</span>}
            {entry.is_private && <span className="badge">private</span>}
            {entry.is_archived && <span className="badge">archived</span>}
            {entry.description && <span>{entry.description}</span>}
          </li>
        ))}
      </ul>
      <form onSubmit={submitManual}>
        <label>
          <span>Or enter owner/name</span>
          <input
            value={manual}
            onChange={(event) => setManual(event.target.value)}
          />
        </label>
        {manualInvalid && <p role="alert">Use the form owner/name.</p>}
        <button
          type="submit"
          disabled={manual === "" || manualInvalid || link.isPending}
        >
          Link
        </button>
      </form>
      {link.isError && (
        <p role="alert">{`Could not link the repository: ${linkReason(link.error)}`}</p>
      )}
      <button type="button" onClick={onClose}>
        Close
      </button>
    </div>
  );
}
