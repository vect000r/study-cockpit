import ImportDropzone from "../components/ImportDropzone";
import JobList from "../components/JobList";
import SourceList from "../components/SourceList";
import { useCourse } from "../lib/course";

export default function Home() {
  const { course } = useCourse();
  return (
    <section>
      <h1>Home</h1>
      <ImportDropzone course={course} />
      <JobList course={course} />
      <h2>Sources</h2>
      <SourceList course={course} />
    </section>
  );
}
