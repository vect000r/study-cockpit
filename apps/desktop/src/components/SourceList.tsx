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
    return <p className="empty">No sources yet. Drop a file above to import it.</p>;
  }
  return (
    <ul className="source-list" aria-label="Sources">
      {list.map((source) => (
        <li key={source.doc_id}>
          <strong>{source.title}</strong>
          <span>{source.pages === null ? source.source_file : `${source.pages} pages`}</span>
        </li>
      ))}
    </ul>
  );
}
