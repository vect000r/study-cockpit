import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { ApiError, api } from "../../lib/api";
import { generatedSchema } from "../../lib/schemas";
import ProposalList from "./ProposalList";

export type Origin =
  { chunk_ids: string[] } | { doc_id: string; pages?: number[] };

interface Props {
  course: string;
  origin: Origin;
  onClose: () => void;
}

const MESSAGES: Record<string, string> = {
  rate_limited: "Too many runs this hour.",
  usage_limit:
    "Your Claude plan limit is reached. Wait, or switch to your own API key in Settings.",
  not_signed_in:
    "Claude Code is not signed in. Run `claude` in a terminal and log in.",
  bad_model_output: "Claude did not return usable cards. Try again.",
  no_material: "There is no source text to make cards from.",
};

export default function GenerateDialog({ course, origin, onClose }: Props) {
  const [count, setCount] = useState(5);
  const [style, setStyle] = useState("basic");
  const [deck, setDeck] = useState("");
  const [saved, setSaved] = useState<number | null>(null);
  const [usedDeck, setUsedDeck] = useState("");
  const generate = useMutation({
    onMutate: () => setUsedDeck(deck.trim()),
    mutationFn: () =>
      api.post(
        "/cards/generate",
        { course, from: origin, count, style },
        generatedSchema,
      ),
  });
  const code =
    generate.error instanceof ApiError ? generate.error.code : "error";

  return (
    <div role="dialog" aria-label="Make cards">
      <h2>Make cards</h2>
      <label>
        Cards
        <input
          type="number"
          min={1}
          max={30}
          value={count}
          onChange={(event) => setCount(Number(event.target.value))}
        />
      </label>
      <label>
        Style
        <select
          value={style}
          onChange={(event) => setStyle(event.target.value)}
        >
          <option value="basic">Question and answer</option>
          <option value="cloze">Fill in the blank</option>
        </select>
      </label>
      <label>
        Deck
        <input value={deck} onChange={(event) => setDeck(event.target.value)} />
      </label>
      <button
        type="button"
        disabled={!course || deck.trim() === "" || generate.isPending}
        onClick={() => generate.mutate()}
      >
        Generate
      </button>
      <button type="button" onClick={onClose}>
        Close
      </button>
      {generate.isPending && <p role="status">Writing cards…</p>}
      {generate.isError && (
        <p role="alert">
          {MESSAGES[code] ?? `Something went wrong (${code}).`}
        </p>
      )}
      {saved !== null && <p role="status">{saved} cards saved.</p>}
      {generate.data && (
        <ProposalList
          generated={generate.data}
          course={course}
          deck={usedDeck}
          onSaved={setSaved}
        />
      )}
    </div>
  );
}
