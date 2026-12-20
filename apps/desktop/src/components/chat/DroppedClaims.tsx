import type { AnswerResult } from "../../lib/schemas";

export default function DroppedClaims({ dropped }: { dropped: AnswerResult["dropped"] }) {
  if (dropped.length === 0) {
    return null;
  }
  const noun = dropped.length === 1 ? "claim" : "claims";
  return (
    <details className="dropped">
      <summary>{`${dropped.length} ${noun} removed: no supporting passage`}</summary>
      <ul>
        {dropped.map((claim, index) => (
          <li key={index}>{claim.text}</li>
        ))}
      </ul>
    </details>
  );
}
