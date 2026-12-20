import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../../lib/api";
import { docIdOf, fetchSidecar } from "../../lib/files";
import { configSchema, sourceSchema, type Citation } from "../../lib/schemas";
import type { Origin } from "../cards/GenerateDialog";
import MarkdownSpanView from "./MarkdownSpanView";
import PdfView from "./PdfView";

interface Props {
  citation: Citation;
  onClose: () => void;
  onMakeCards?: (course: string, origin: Origin) => void;
}

export default function SourcePane({ citation, onClose, onMakeCards }: Props) {
  const docId = docIdOf(citation.chunk_id);
  const location = citation.locations.find((entry) => entry.page !== null);
  const [scale, setScale] = useState(1);
  const [page, setPage] = useState<number | null>(null);
  const [pages, setPages] = useState(0);
  const source = useQuery({
    queryKey: ["source", docId],
    queryFn: () => api.get(`/sources/${docId}`, sourceSchema),
    retry: false,
  });
  const config = useQuery({
    queryKey: ["config"],
    queryFn: () => api.get("/config", configSchema),
    retry: false,
  });
  const isPdf = source.data?.source_file.toLowerCase().endsWith(".pdf") && location !== undefined;
  const content = useQuery({
    queryKey: ["source-content", docId, isPdf],
    enabled: source.isSuccess,
    queryFn: async () => {
      const response = await fetchSidecar(`/sources/${docId}/${isPdf ? "file" : "markdown"}`);
      return isPdf ? await response.arrayBuffer() : await response.text();
    },
    retry: false,
  });
  const current = page ?? location?.page ?? 1;
  const vaultName = config.data?.vault_path?.split(/[\\/]/).filter(Boolean).pop();
  const note = source.data && `${config.data?.courses_dir}/${source.data.course}/Sources/${source.data.slug}`;

  return (
    <aside className="source-pane" aria-label="Source viewer">
      <header>
        <strong>{source.data?.title ?? "Source"}</strong>
        <button type="button" onClick={onClose}>
          Close
        </button>
      </header>
      {(source.isError || content.isError) && <p role="alert">Could not open this source.</p>}
      {isPdf && (
        <div className="viewer-controls">
          <button type="button" aria-label="Zoom out" onClick={() => setScale((value) => Math.max(0.5, value - 0.25))}>
            -
          </button>
          <button type="button" aria-label="Zoom in" onClick={() => setScale((value) => Math.min(3, value + 0.25))}>
            +
          </button>
          <input
            type="number"
            aria-label="Page number"
            min={1}
            max={pages || undefined}
            value={current}
            onChange={(event) => setPage(Math.max(1, Number(event.target.value) || 1))}
          />
        </div>
      )}
      {onMakeCards && source.data && (
        <button
          type="button"
          onClick={() =>
            onMakeCards(
              source.data.course,
              isPdf ? { doc_id: docId, pages: [current] } : { doc_id: docId },
            )
          }
        >
          {isPdf ? `Make cards from page ${current}` : "Make cards from this source"}
        </button>
      )}
      {vaultName && note && (
        <a href={`obsidian://open?vault=${encodeURIComponent(vaultName)}&file=${encodeURIComponent(note)}`}>
          Open in Obsidian
        </a>
      )}
      {content.data instanceof ArrayBuffer && (
        <PdfView data={content.data} page={current} locations={citation.locations} scale={scale} onPages={setPages} />
      )}
      {typeof content.data === "string" && <MarkdownSpanView text={content.data} quote={citation.quote} />}
    </aside>
  );
}
