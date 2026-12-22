import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import CardsSummary from "../components/home/CardsSummary";
import CoursePanel from "../components/home/CoursePanel";
import RecentChats from "../components/home/RecentChats";
import RepoStrip from "../components/home/RepoStrip";
import SetupBanner from "../components/home/SetupBanner";
import UpcomingDeadlines from "../components/home/UpcomingDeadlines";
import { api } from "../lib/api";
import { useCourse } from "../lib/course";
import { overviewSchema, type Overview } from "../lib/schemas";

const DAY_MS = 86_400_000;

function daysUntil(start: string, now: Date): number {
  const due = new Date(`${start.slice(0, 10)}T00:00:00`).getTime();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  return Math.round((due - today) / DAY_MS);
}

function when(days: number): string {
  if (days <= 0) return "today";
  if (days === 1) return "tomorrow";
  return `in ${days} days`;
}

function Hero({ data }: { data: Overview }) {
  const now = new Date();
  const next = data.deadlines.next.slice(0, 3);
  const first = next[0];
  return (
    <section className="hero span-8" aria-label="Today">
      <p className="hero-date">
        {now.toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" })} · {data.title}
      </p>
      <h1>
        {first ? (
          <>
            <em>{first.title}</em> is {when(daysUntil(first.start, now))}.
          </>
        ) : (
          <>Nothing due. A good day to <em>review</em>.</>
        )}
      </h1>
      {next.length > 0 && (
        <ul className="todo">
          {next.map((item) => {
            const days = daysUntil(item.start, now);
            return (
              <li key={item.id}>
                <span>{item.title}</span>
                <small className={days <= 3 ? "soon" : undefined}>{when(days)}</small>
              </li>
            );
          })}
        </ul>
      )}
      <dl className="hero-stats">
        <div>
          <dt>Sources</dt>
          <dd>{data.sources.count}</dd>
        </div>
        <div>
          <dt>Cards</dt>
          <dd>{data.cards.total}</dd>
        </div>
        <div>
          <dt>Answers</dt>
          <dd>{data.chats.recent.length}</dd>
        </div>
      </dl>
    </section>
  );
}

export default function Home() {
  const { course } = useCourse();
  const overview = useQuery({
    queryKey: ["sources", course, "overview"],
    queryFn: () => api.get(`/overview?course=${encodeURIComponent(course)}`, overviewSchema),
    enabled: course !== "",
    retry: false,
  });
  const data = overview.data;
  return (
    <section className="today">
      <SetupBanner />
      {!course && (
        <div className="view-head">
          <h1>Today</h1>
          <p className="empty">Create a course with the + button to get started.</p>
        </div>
      )}
      {overview.isError && <p role="alert">Could not load the course overview.</p>}
      {course && data && (
        <>
          <Link className="askbar" to="/chat" state={{ everything: false }}>
            <span>Ask about this course</span>
            <span className="askbar-go" aria-hidden="true">
              Ask
            </span>
          </Link>
          <div className="grid">
            <Hero data={data} />
            <UpcomingDeadlines part={data.deadlines} />
            <CoursePanel
              title="Sources"
              to="/sources"
              link="All sources"
              className="span-8"
              error={data.sources.error}
              empty={data.sources.count === 0 ? <p className="empty">No sources yet. Drop files anywhere in the window.</p> : null}
            >
              <p className="hint">{data.sources.count} sources</p>
              <ul className="rows">
                {data.sources.recent.map((source) => (
                  <li key={source.doc_id}>
                    <span className="ext">{source.source_file.split(".").pop()?.toUpperCase()}</span>
                    <b>{source.title}</b>
                    <span className="hint mono">{source.pages === null ? "" : `${source.pages} pages`}</span>
                  </li>
                ))}
              </ul>
            </CoursePanel>
            <CardsSummary part={data.cards} />
            <RecentChats part={data.chats} />
            <RepoStrip part={data.repos} />
          </div>
        </>
      )}
    </section>
  );
}
