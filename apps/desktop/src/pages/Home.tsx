import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import CardsSummary from "../components/home/CardsSummary";
import CoursePanel from "../components/home/CoursePanel";
import RecentChats from "../components/home/RecentChats";
import RepoStrip from "../components/home/RepoStrip";
import SetupBanner from "../components/home/SetupBanner";
import UpcomingDeadlines from "../components/home/UpcomingDeadlines";
import ImportDropzone from "../components/ImportDropzone";
import JobList from "../components/JobList";
import { api } from "../lib/api";
import { useCourse } from "../lib/course";
import { overviewSchema } from "../lib/schemas";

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
    <section>
      <h1>Home</h1>
      <SetupBanner />
      <ImportDropzone course={course} />
      <JobList course={course} />
      {!course && <p className="empty">Pick a course to see its overview.</p>}
      {overview.isError && <p role="alert">Could not load the course overview.</p>}
      {course && data && (
        <>
          <p>
            <Link to="/chat" state={{ everything: false }}>
              Ask about this course
            </Link>
          </p>
          <div className="panels">
            <CoursePanel
              title="Sources"
              to="/"
              error={data.sources.error}
              empty={data.sources.count === 0 ? <p className="empty">No sources yet. Drop a file above.</p> : null}
            >
              <p>{data.sources.count} sources</p>
              <ul>
                {data.sources.recent.map((source) => (
                  <li key={source.doc_id}>{source.title}</li>
                ))}
              </ul>
            </CoursePanel>
            <RecentChats part={data.chats} />
            <CardsSummary part={data.cards} />
            <UpcomingDeadlines part={data.deadlines} />
            <RepoStrip part={data.repos} />
          </div>
        </>
      )}
    </section>
  );
}
