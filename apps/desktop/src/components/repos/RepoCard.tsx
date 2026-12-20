import { openUrl } from "@tauri-apps/plugin-opener";
import { useState } from "react";

import type { RepoEntry } from "../../lib/schemas";

const CI_LABELS = {
  success: "CI passing",
  failure: "CI failing",
  none: "No CI",
} as const;
const ERROR_TEXT: Record<string, string> = {
  gh_not_found: "Repository not found.",
  gh_timeout: "GitHub took too long to answer.",
  invalid_repo: "Not a valid repository name.",
};

interface Props {
  entry: RepoEntry;
  onUnlink: (repo: string) => void;
  unlinking: boolean;
}

export default function RepoCard({ entry, onUnlink, unlinking }: Props) {
  const [confirming, setConfirming] = useState(false);
  const commit = entry.last_commit;
  return (
    <li className="repo-card">
      <a
        href={entry.url}
        onClick={(event) => {
          event.preventDefault();
          void openUrl(entry.url);
        }}
      >
        {entry.repo}
      </a>
      {entry.error ? (
        <p role="alert">
          {ERROR_TEXT[entry.error] ?? "Could not read this repository."}
        </p>
      ) : (
        <div className="repo-facts">
          <span>
            {commit
              ? `${commit.sha} ${commit.message}${commit.date ? ` (${commit.date.slice(0, 10)})` : ""}`
              : "No commits"}
          </span>
          <span>{`${entry.open_issues} open issues, ${entry.open_prs} open PRs`}</span>
          <span className={`ci-badge ci-${entry.ci}`}>
            {CI_LABELS[entry.ci]}
          </span>
          {entry.deadline && (
            <span>{`${entry.deadline.title}: ${entry.deadline.days_left} days left`}</span>
          )}
        </div>
      )}
      {confirming ? (
        <span className="actions">
          <button
            type="button"
            disabled={unlinking}
            onClick={() => onUnlink(entry.repo)}
          >
            Confirm unlink
          </button>
          <button type="button" onClick={() => setConfirming(false)}>
            Cancel
          </button>
        </span>
      ) : (
        <button type="button" onClick={() => setConfirming(true)}>
          Unlink
        </button>
      )}
    </li>
  );
}
