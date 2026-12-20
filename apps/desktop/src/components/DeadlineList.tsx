import { openUrl } from "@tauri-apps/plugin-opener";

import { daysLabel, daysLeft, groupDeadlines, startOf } from "../lib/deadlines";
import type { CalendarDeadline } from "../lib/schemas";

interface Props {
  rows: CalendarDeadline[];
  now: Date;
  onEdit: (row: CalendarDeadline) => void;
  onDelete: (row: CalendarDeadline) => void;
}

function when(row: CalendarDeadline): string {
  const start = startOf(row);
  return row.all_day ? start.toLocaleDateString() : start.toLocaleString();
}

export default function DeadlineList({ rows, now, onEdit, onDelete }: Props) {
  if (rows.length === 0) {
    return <p className="empty">No upcoming deadlines.</p>;
  }
  return (
    <>
      {groupDeadlines(rows, now).map((group) => (
        <section key={group.key} aria-label={group.label}>
          <h2>{group.label}</h2>
          <ul>
            {group.rows.map((row) => (
              <li key={row.id}>
                <strong>{row.title}</strong> <span>{row.course ?? "Other"}</span>{" "}
                {row.read_only && (
                  <>
                    <span>{row.calendar}</span> <span>external</span>{" "}
                  </>
                )}
                <span>{when(row)}</span>{" "}
                <span>{daysLabel(daysLeft(row, now))}</span>
                {row.link && (
                  <button
                    type="button"
                    onClick={() => void openUrl(row.link ?? "")}
                  >
                    Open in Google Calendar
                  </button>
                )}
                {!row.read_only && (
                  <>
                    <button type="button" onClick={() => onEdit(row)}>
                      Edit
                    </button>
                    <button type="button" onClick={() => onDelete(row)}>
                      Delete
                    </button>
                  </>
                )}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  );
}
