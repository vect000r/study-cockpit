import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../../lib/api";
import { sourcesSchema } from "../../lib/schemas";
import type { Origin } from "./GenerateDialog";

interface Props {
  course: string;
  onPick: (origin: Origin) => void;
}

export default function SourcePicker({ course, onPick }: Props) {
  const [docId, setDocId] = useState("");
  const [pages, setPages] = useState("");
  const sources = useQuery({
    queryKey: ["sources", course],
    queryFn: () => api.get(`/sources?course=${encodeURIComponent(course)}`, sourcesSchema),
    enabled: course !== "",
    retry: false,
  });
  const list = sources.data ?? [];
  const numbers = pages
    .split(",")
    .map((item) => Number(item.trim()))
    .filter((item) => Number.isInteger(item) && item > 0);
  return (
    <div className="actions">
      <label>
        Source
        <select value={docId} onChange={(event) => setDocId(event.target.value)}>
          <option value="">Choose a source</option>
          {list.map((source) => (
            <option key={source.doc_id} value={source.doc_id}>
              {source.title}
            </option>
          ))}
        </select>
      </label>
      <label>
        Pages
        <input
          value={pages}
          placeholder="all, or 3, 4, 5"
          onChange={(event) => setPages(event.target.value)}
        />
      </label>
      <button
        type="button"
        disabled={!docId}
        onClick={() =>
          onPick(numbers.length > 0 ? { doc_id: docId, pages: numbers } : { doc_id: docId })
        }
      >
        Make cards
      </button>
    </div>
  );
}
