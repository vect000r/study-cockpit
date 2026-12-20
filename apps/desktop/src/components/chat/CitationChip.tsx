import type { Citation } from "../../lib/schemas";

interface Props {
  citation: Citation;
  onOpen: (citation: Citation) => void;
}

export default function CitationChip({ citation, onOpen }: Props) {
  const page = citation.locations.find((location) => location.page !== null)?.page;
  const place = page === undefined || page === null ? "source" : `p. ${page}`;
  const label = citation.title ? `${citation.title}, ${place}` : place;
  return (
    <button
      type="button"
      className="chip"
      title={citation.quote}
      aria-label={`Open ${label}: ${citation.quote}`}
      onClick={() => onOpen(citation)}
    >
      {label}
    </button>
  );
}
