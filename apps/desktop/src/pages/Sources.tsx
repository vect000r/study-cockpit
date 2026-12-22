import SourceList from "../components/SourceList";
import { useCourse } from "../lib/course";

export default function Sources() {
  const { course } = useCourse();
  return (
    <section>
      <div className="view-head">
        <h1>Sources</h1>
        <p className="hint">Everything imported into this course. Drop files anywhere to add more.</p>
      </div>
      <div className="card">
        <SourceList course={course} />
      </div>
    </section>
  );
}
