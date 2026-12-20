import type { AnswerResult, Citation } from "../../lib/schemas";
import AnswerView from "./AnswerView";
import ProgressLine from "./ProgressLine";

export interface Turn {
  id: number;
  question: string;
  progress: string;
  result: AnswerResult | null;
  errorCode: string | null;
}

interface Props {
  turns: Turn[];
  errorText: (code: string) => string;
  onOpenCitation: (citation: Citation) => void;
  onMakeCards?: (chunkIds: string[]) => void;
}

export default function MessageList({ turns, errorText, onOpenCitation, onMakeCards }: Props) {
  return (
    <div className="messages">
      {turns.map((turn) => (
        <article key={turn.id} className="turn">
          <p className="question">{turn.question}</p>
          <div aria-live="polite">
            {turn.result && (
              <AnswerView
                result={turn.result}
                onOpenCitation={onOpenCitation}
                onMakeCards={onMakeCards}
              />
            )}
          </div>
          {turn.errorCode && <p role="alert">{errorText(turn.errorCode)}</p>}
          {!turn.result && !turn.errorCode && <ProgressLine kind={turn.progress} />}
        </article>
      ))}
    </div>
  );
}
