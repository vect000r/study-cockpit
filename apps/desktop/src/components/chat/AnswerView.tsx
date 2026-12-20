import type { AnswerResult, Citation } from "../../lib/schemas";
import CitationChip from "./CitationChip";
import DroppedClaims from "./DroppedClaims";

interface Props {
  result: AnswerResult;
  onOpenCitation: (citation: Citation) => void;
}

export default function AnswerView({ result, onOpenCitation }: Props) {
  if (result.status === "refused" || result.segments.length === 0) {
    return (
      <div className="answer">
        <p>Not found in your sources.</p>
        <p className="hint">Import more material or widen the scope to search everything.</p>
        <DroppedClaims dropped={result.dropped} />
      </div>
    );
  }
  return (
    <div className="answer">
      {result.segments.map((segment, index) => (
        <p key={index}>
          {segment.text}{" "}
          {segment.citations.map((citation) => (
            <CitationChip
              key={`${citation.chunk_id}:${citation.quote}`}
              citation={citation}
              onOpen={onOpenCitation}
            />
          ))}
        </p>
      ))}
      <DroppedClaims dropped={result.dropped} />
    </div>
  );
}
