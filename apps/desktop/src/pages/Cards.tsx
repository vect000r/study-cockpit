import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { save } from "@tauri-apps/plugin-dialog";

import CardTable from "../components/cards/CardTable";
import GenerateDialog, { type Origin } from "../components/cards/GenerateDialog";
import SourcePicker from "../components/cards/SourcePicker";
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
  const [origin, setOrigin] = useState<Origin | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const sync = useMutation({
    mutationFn: () => api.post("/anki/sync", { course }, syncReportSchema),
    onSuccess: () => setRefreshKey((key) => key + 1),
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
      <SourcePicker course={course} onPick={setOrigin} />
      {origin && (
        <GenerateDialog
          course={course}
          origin={origin}
          onClose={() => {
            setOrigin(null);
            setRefreshKey((key) => key + 1);
          }}
        />
      )}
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
      <CardTable course={course} refreshKey={refreshKey} />
    </section>
  );
}
