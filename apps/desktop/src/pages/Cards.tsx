import { useMutation } from "@tanstack/react-query";
import { save } from "@tauri-apps/plugin-dialog";

import { ApiError, api } from "../lib/api";
import { useCourse } from "../lib/course";
import { exportResultSchema, syncReportSchema } from "../lib/schemas";

const SYNC_ERRORS: Record<string, string> = {
  anki_bad_response:
    "Anki answered with something unexpected. Check that the AnkiConnect add-on is installed.",
  anki_rejected:
    "Anki rejected the request. Check the AnkiConnect add-on and try again.",
};

export default function Cards() {
  const { course } = useCourse();
  const sync = useMutation({
    mutationFn: () => api.post("/anki/sync", { course }, syncReportSchema),
  });
  const exportPackage = useMutation({
    mutationFn: async () => {
      const path = await save({
        defaultPath: `${course}.apkg`,
        filters: [{ name: "Anki package", extensions: ["apkg"] }],
      });
      return path
        ? api.post(
            "/anki/export",
            { course, path, overwrite: true },
            exportResultSchema,
          )
        : null;
    },
  });
  const unreachable =
    sync.error instanceof ApiError && sync.error.code === "anki_unreachable";
  const report = sync.data;
  return (
    <section>
      <h1>Cards</h1>
      <div className="actions">
        <button
          type="button"
          disabled={!course || sync.isPending}
          onClick={() => sync.mutate()}
        >
          Sync to Anki
        </button>
        {(unreachable || exportPackage.isPending) && (
          <button
            type="button"
            disabled={exportPackage.isPending}
            onClick={() => exportPackage.mutate()}
          >
            Export .apkg
          </button>
        )}
      </div>
      {unreachable && (
        <p role="alert">Anki is not running. Open Anki or export a package.</p>
      )}
      {sync.isError && !unreachable && (
        <p role="alert">
          {(sync.error instanceof ApiError && SYNC_ERRORS[sync.error.code]) ||
            "Sync failed."}
        </p>
      )}
      {report && (
        <p role="status">
          {report.added} added, {report.updated} updated, {report.unchanged}{" "}
          unchanged, {report.moved} moved, {report.orphans.length} only in Anki,{" "}
          {report.errors.length} errors
        </p>
      )}
      {exportPackage.data && (
        <p role="status">Exported {exportPackage.data.notes} cards.</p>
      )}
    </section>
  );
}
