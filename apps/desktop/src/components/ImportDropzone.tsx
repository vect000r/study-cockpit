import { useMutation } from "@tanstack/react-query";
import { getCurrentWebview } from "@tauri-apps/api/webview";
import { open } from "@tauri-apps/plugin-dialog";
import { useEffect, useState } from "react";

import { api } from "../lib/api";
import { IMPORT_EXTENSIONS, submittedSchema } from "../lib/schemas";

function importable(paths: string[]): string[] {
  return paths.filter((path) => IMPORT_EXTENSIONS.includes(path.split(".").pop()?.toLowerCase() ?? ""));
}

export default function ImportDropzone({ course }: { course: string }) {
  const [ocr, setOcr] = useState(false);
  const [hovering, setHovering] = useState(false);
  const submit = useMutation({
    mutationFn: (paths: string[]) => api.post("/ingest", { course, paths, ocr }, submittedSchema),
  });
  const { mutate } = submit;

  useEffect(() => {
    if (!course) {
      return undefined;
    }
    const unlisten = getCurrentWebview().onDragDropEvent((event) => {
      const { payload } = event;
      setHovering(payload.type === "over" || payload.type === "enter");
      if (payload.type === "drop") {
        const paths = importable(payload.paths);
        if (paths.length > 0) {
          mutate(paths);
        }
      }
    });
    return () => {
      void unlisten.then((stop) => stop());
    };
  }, [course, mutate]);

  async function pick() {
    const chosen = await open({
      multiple: true,
      filters: [{ name: "Documents", extensions: IMPORT_EXTENSIONS }],
    });
    if (Array.isArray(chosen) && chosen.length > 0) {
      mutate(chosen);
    }
  }

  return (
    <>
      {hovering && course && (
        <div className="drop-overlay" aria-hidden="true">
          <div>
            Drop to add to {course}
            <small>PDF, DOCX, PPTX, images, HTML or Markdown</small>
          </div>
        </div>
      )}
      <div className={hovering ? "dropzone hovering" : "dropzone"}>
        <p>{course ? "Drop files anywhere, or" : "Choose a course first"}</p>
        <button type="button" className="primary" disabled={!course} onClick={pick}>
          Choose files
        </button>
        <label className="check">
          <input type="checkbox" checked={ocr} onChange={(event) => setOcr(event.target.checked)} />
          <span>OCR (for scanned PDFs, slower)</span>
        </label>
        {submit.isError && <p role="alert">Could not start the import.</p>}
      </div>
    </>
  );
}
