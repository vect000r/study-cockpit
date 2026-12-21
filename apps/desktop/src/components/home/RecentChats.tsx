import type { Overview } from "../../lib/schemas";
import CoursePanel from "./CoursePanel";

export default function RecentChats({ part }: { part: Overview["chats"] }) {
  const empty = part.recent.length === 0 ? <p className="empty">No chats yet.</p> : null;
  return (
    <CoursePanel title="Chats" to="/chat" error={part.error} empty={empty}>
      <ul>
        {part.recent.map((chat) => (
          <li key={chat.path}>
            {chat.title} <span className="hint">{chat.date}</span>
          </li>
        ))}
      </ul>
    </CoursePanel>
  );
}
