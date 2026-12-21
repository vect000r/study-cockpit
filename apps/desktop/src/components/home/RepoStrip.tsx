import type { Overview } from "../../lib/schemas";
import CoursePanel from "./CoursePanel";

export default function RepoStrip({ part }: { part: Overview["repos"] }) {
  const empty = part.entries.length === 0 ? <p className="empty">No linked repositories.</p> : null;
  return (
    <CoursePanel title="Repos" to="/repos" error={part.error} empty={empty}>
      <ul>
        {part.entries.map((entry) => (
          <li key={entry.repo}>
            {entry.repo} <span className="hint">CI {entry.ci}</span>
            {entry.deadline && (
              <span className="hint">
                {" "}
                {entry.deadline.title} in {entry.deadline.days_left} days
              </span>
            )}
          </li>
        ))}
      </ul>
    </CoursePanel>
  );
}
