import type { Overview } from "../../lib/schemas";
import CoursePanel from "./CoursePanel";

function MonthGrid({ days }: { days: string[] }) {
  const today = new Date();
  const year = today.getFullYear();
  const month = today.getMonth();
  const offset = (new Date(year, month, 1).getDay() + 6) % 7;
  const count = new Date(year, month + 1, 0).getDate();
  const marked = new Set(days);
  const pad = (value: number) => String(value).padStart(2, "0");
  return (
    <div className="month" aria-hidden="true">
      <p className="month-name">{today.toLocaleDateString(undefined, { month: "long", year: "numeric" })}</p>
      <div className="days">
        {["M", "T", "W", "T", "F", "S", "S"].map((name, index) => (
          <span key={index} className="weekday">
            {name}
          </span>
        ))}
        {Array.from({ length: offset }, (_, index) => (
          <span key={`gap-${index}`} />
        ))}
        {Array.from({ length: count }, (_, index) => {
          const day = index + 1;
          const key = `${year}-${pad(month + 1)}-${pad(day)}`;
          const classes = ["day"];
          if (day === today.getDate()) classes.push("today");
          if (marked.has(key)) classes.push("due");
          return (
            <span key={key} className={classes.join(" ")}>
              {day}
            </span>
          );
        })}
      </div>
    </div>
  );
}

export default function UpcomingDeadlines({ part }: { part: Overview["deadlines"] }) {
  const empty =
    part.next.length === 0 ? <p className="empty">No upcoming deadlines, or Google is not connected.</p> : null;
  return (
    <CoursePanel title="Deadlines" to="/deadlines" link="All deadlines" className="span-4" error={part.error} empty={empty}>
      <MonthGrid days={part.next.map((item) => item.start.slice(0, 10))} />
      <ul className="deadline-list">
        {part.next.map((item) => {
          const date = new Date(`${item.start.slice(0, 10)}T00:00:00`);
          return (
            <li key={item.id}>
              <span className="date mono">
                {date.toLocaleDateString(undefined, { month: "short" })}
                <b>{date.getDate()}</b>
              </span>
              <span>
                {item.title} <span className="hint">{item.start.slice(0, 10)}</span>
              </span>
            </li>
          );
        })}
      </ul>
    </CoursePanel>
  );
}
