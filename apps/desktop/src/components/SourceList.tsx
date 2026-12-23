import { useQuery } from "@tanstack/react-query";

import { api } from "../lib/api";
import { sourcesSchema } from "../lib/schemas";

export default function SourceList({ course }: { course: string }) {
  const sources = useQuery({
    queryKey: ["sources", course],
    queryFn: () => api.get(`/sources?course=${encodeURIComponent(course)}`, sourcesSchema),
    enabled: course !== "",
    retry: false,
  });
  if (!course) {
    return <p className="empty">Pick a course to see its sources.</p>;
  }
  if (sources.isError) {
    return <p role="alert">Could not load the sources.</p>;
  }
  const list = sources.data ?? [];
  if (list.length === 0) {
    return <p className="empty">No sources yet. Drop files anywhere in the window to import them.</p>;
  }
  return (
    <table className="source-list" aria-label="Sources">
      <thead>
        <tr>
          <th>Name</th>
          <th>Type</th>
          <th>Size</th>
        </tr>
      </thead>
      <tbody>
        {list.map((source) => (
          <tr key={source.doc_id}>
            <td>
              <strong>{source.title}</strong>
              <span className="hint"> {source.source_file}</span>
            </td>
            <td>
              <span className="ext">{source.source_file.split(".").pop()?.toUpperCase() ?? ""}</span>
            </td>
            <td className="mono">{source.pages === null ? "" : `${source.pages} pages`}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
