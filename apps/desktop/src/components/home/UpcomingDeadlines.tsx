import type { Overview } from "../../lib/schemas";
import CoursePanel from "./CoursePanel";

export default function UpcomingDeadlines({ part }: { part: Overview["deadlines"] }) {
  const empty =
    part.next.length === 0 ? <p className="empty">No upcoming deadlines, or Google is not connected.</p> : null;
  return (
    <CoursePanel title="Deadlines" to="/deadlines" error={part.error} empty={empty}>
      <ul>
        {part.next.map((item) => (
          <li key={item.id}>
            {item.title} <span className="hint">{item.start.slice(0, 10)}</span>
          </li>
        ))}
      </ul>
    </CoursePanel>
  );
}
