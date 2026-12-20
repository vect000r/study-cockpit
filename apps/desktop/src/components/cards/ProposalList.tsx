import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { ApiError, api } from "../../lib/api";
import { acceptedSchema, type Generated } from "../../lib/schemas";
import ProposalCard, { type Draft } from "./ProposalCard";

interface Props {
  generated: Generated;
  course: string;
  deck: string;
  onSaved: (count: number) => void;
}

export default function ProposalList({
  generated,
  course,
  deck,
  onSaved,
}: Props) {
  const { proposals, rejected } = generated;
  const [drafts, setDrafts] = useState<Draft[]>(
    proposals.map((proposal) => ({
      front: proposal.front,
      back: proposal.back,
      selected: !proposal.duplicate,
    })),
  );
  const [discarded, setDiscarded] = useState<Set<number>>(new Set());
  const save = useMutation({
    mutationFn: (indexes: number[]) =>
      api.post(
        "/cards/accept",
        {
          course,
          deck,
          proposals: indexes.map((index) => ({
            front: drafts[index].front,
            back: drafts[index].back,
            chunk_id: proposals[index].chunk_id,
            quote: proposals[index].quote,
            page: proposals[index].page,
          })),
        },
        acceptedSchema,
      ),
    onSuccess: (result) => onSaved(result.added.length),
  });
  const visible = proposals
    .map((_, index) => index)
    .filter((index) => !discarded.has(index));
  const chosen = visible.filter((index) => drafts[index].selected);
  const everyValid = visible.filter((index) => !proposals[index].duplicate);

  function change(index: number, patch: Partial<Draft>) {
    setDrafts((all) =>
      all.map((draft, at) => (at === index ? { ...draft, ...patch } : draft)),
    );
  }

  return (
    <div className="proposals">
      <ul>
        {visible.map((index) => (
          <ProposalCard
            key={index}
            proposal={proposals[index]}
            draft={drafts[index]}
            onChange={(patch) => change(index, patch)}
            onDiscard={() => setDiscarded(new Set([...discarded, index]))}
          />
        ))}
        {rejected.map((item, index) => (
          <li
            key={`rejected-${index}`}
            className="proposal rejected"
            aria-disabled="true"
          >
            <input type="checkbox" disabled aria-label="Select" />
            <p>{item.front}</p>
            <p className="empty">Not usable: {item.reason}</p>
          </li>
        ))}
      </ul>
      <div className="actions">
        <button
          type="button"
          disabled={chosen.length === 0 || save.isPending || save.isSuccess}
          onClick={() => save.mutate(chosen)}
        >
          Accept selected ({chosen.length})
        </button>
        <button
          type="button"
          disabled={everyValid.length === 0 || save.isPending || save.isSuccess}
          onClick={() => save.mutate(everyValid)}
        >
          Accept all valid
        </button>
      </div>
      {save.isSuccess &&
        save.data.rejected.map((item, index) => (
          <p key={`server-${index}`} role="status">
            Not saved: {item.front} ({item.reason})
          </p>
        ))}
      {save.isError && (
        <p role="alert">
          Could not save:{" "}
          {save.error instanceof ApiError ? save.error.code : "error"}
        </p>
      )}
    </div>
  );
}
