import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import LinkRepoDialog from "../components/repos/LinkRepoDialog";
import RepoCard from "../components/repos/RepoCard";
import { api } from "../lib/api";
import { useCourse } from "../lib/course";
import {
  courseSchema,
  repoEntriesSchema,
  setupStatusSchema,
} from "../lib/schemas";

const DEFAULT_HINT = "Install GitHub CLI and run `gh auth login`";

export default function Repos() {
  const { course } = useCourse();
  const queryClient = useQueryClient();
  const [linking, setLinking] = useState(false);
  const path = `/repos?course=${encodeURIComponent(course)}`;
  const repos = useQuery({
    queryKey: ["repos", course],
    queryFn: () => api.get(path, repoEntriesSchema),
    enabled: course !== "",
    retry: false,
  });
  const setup = useQuery({
    queryKey: ["setup-status"],
    queryFn: () => api.get("/setup/status", setupStatusSchema),
    retry: false,
  });
  const refresh = useMutation({
    mutationFn: () => api.get(`${path}&refresh=true`, repoEntriesSchema),
    onSuccess: (data) => queryClient.setQueryData(["repos", course], data),
  });
  const unlink = useMutation({
    mutationFn: (repo: string) =>
      api.delete(
        `/repos/link?course=${encodeURIComponent(course)}&repo=${encodeURIComponent(repo)}`,
        courseSchema,
      ),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["repos", course] });
      await queryClient.invalidateQueries({ queryKey: ["courses"] });
    },
  });
  const hint =
    setup.data?.find((item) => item.id === "gh")?.hint ?? DEFAULT_HINT;
  const list = repos.data ?? [];
  const ghProblem = list.some(
    (entry) => entry.error === "gh_missing" || entry.error === "gh_auth",
  );

  return (
    <section>
      <h1>Repos</h1>
      {!course && (
        <p className="empty">Pick a course to see its repositories.</p>
      )}
      {course && (
        <div className="actions">
          <button type="button" onClick={() => setLinking(true)}>
            Link a repository
          </button>
          <button
            type="button"
            disabled={refresh.isPending}
            onClick={() => refresh.mutate()}
          >
            Refresh
          </button>
        </div>
      )}
      {ghProblem && <p role="alert">{hint}</p>}
      {refresh.isError && <p role="alert">Could not refresh the repositories.</p>}
      {unlink.isError && <p role="alert">Could not unlink the repository.</p>}
      {repos.isError && <p role="alert">Could not load the repositories.</p>}
      {course && repos.isSuccess && list.length === 0 && (
        <p className="empty">No repositories linked to this course yet.</p>
      )}
      <ul className="repo-list">
        {list.map((entry) => (
          <RepoCard
            key={entry.repo}
            entry={entry}
            unlinking={unlink.isPending}
            onUnlink={(repo) => unlink.mutate(repo)}
          />
        ))}
      </ul>
      {linking && (
        <LinkRepoDialog
          course={course}
          linked={list.map((entry) => entry.repo)}
          ghHint={hint}
          onClose={() => setLinking(false)}
        />
      )}
    </section>
  );
}
