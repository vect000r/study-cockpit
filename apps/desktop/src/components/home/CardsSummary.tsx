import type { Overview } from "../../lib/schemas";
import CoursePanel from "./CoursePanel";

export default function CardsSummary({ part }: { part: Overview["cards"] }) {
  const empty = part.total === 0 ? <p className="empty">No cards yet.</p> : null;
  return (
    <CoursePanel title="Cards" to="/cards" link="Open cards" className="span-4" error={part.error} empty={empty}>
      <p className="big-number">{part.total} cards</p>
      <ul className="deck-list">
        {Object.entries(part.decks).map(([deck, count]) => (
          <li key={deck}>
            <span>{deck}</span>
            <b className="mono">{count}</b>
          </li>
        ))}
      </ul>
      <p className="hint">
        {part.synced_at ? `Last Anki sync ${part.synced_at.slice(0, 10)}` : "Not synced to Anki"}
      </p>
    </CoursePanel>
  );
}
