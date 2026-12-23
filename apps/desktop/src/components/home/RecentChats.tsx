import type { Overview } from "../../lib/schemas";
import CoursePanel from "./CoursePanel";

export default function RecentChats({ part }: { part: Overview["chats"] }) {
  const empty = part.recent.length === 0 ? <p className="empty">No answers yet. Ask something about this course.</p> : null;
  return (
    <CoursePanel title="Recent answers" to="/chat" link="Ask more" className="span-8" error={part.error} empty={empty}>
      <ul className="recent">
        {part.recent.map((chat) => (
          <li key={chat.path}>
            <b>{chat.title}</b>
            <i>{chat.date}</i>
          </li>
        ))}
      </ul>
    </CoursePanel>
  );
}
