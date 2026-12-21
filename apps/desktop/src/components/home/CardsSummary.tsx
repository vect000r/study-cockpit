import type { Overview } from "../../lib/schemas";
import CoursePanel from "./CoursePanel";

export default function CardsSummary({ part }: { part: Overview["cards"] }) {
  const empty = part.total === 0 ? <p className="empty">No cards yet.</p> : null;
  return (
    <CoursePanel title="Cards" to="/cards" error={part.error} empty={empty}>
      <p>{part.total} cards</p>
      <ul>
        {Object.entries(part.decks).map(([deck, count]) => (
          <li key={deck}>
            {deck}: {count}
          </li>
        ))}
      </ul>
      <p className="hint">
        {part.synced_at ? `Last Anki sync ${part.synced_at.slice(0, 10)}` : "Not synced to Anki"}
      </p>
    </CoursePanel>
  );
}
