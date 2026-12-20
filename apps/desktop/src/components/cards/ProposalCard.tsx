import type { Proposal } from "../../lib/schemas";

export interface Draft {
  front: string;
  back: string;
  selected: boolean;
}

interface Props {
  proposal: Proposal;
  draft: Draft;
  onChange: (change: Partial<Draft>) => void;
  onDiscard: () => void;
}

export default function ProposalCard({
  proposal,
  draft,
  onChange,
  onDiscard,
}: Props) {
  const chip = `${proposal.title} p. ${proposal.page ?? 1}`;
  return (
    <li className="proposal">
      <label>
        <input
          type="checkbox"
          checked={draft.selected}
          onChange={(event) => onChange({ selected: event.target.checked })}
        />
        Select
      </label>
      {proposal.duplicate && <span className="badge">Duplicate</span>}
      <textarea
        aria-label="Front"
        value={draft.front}
        onChange={(event) => onChange({ front: event.target.value })}
      />
      <textarea
        aria-label="Back"
        value={draft.back}
        onChange={(event) => onChange({ back: event.target.value })}
      />
      <button
        type="button"
        className="chip"
        title={proposal.quote}
        aria-label={`Source ${chip}`}
      >
        {chip}
      </button>
      <button type="button" onClick={onDiscard}>
        Discard
      </button>
    </li>
  );
}
