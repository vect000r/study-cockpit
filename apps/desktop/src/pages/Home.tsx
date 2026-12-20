import ImportDropzone from "../components/ImportDropzone";
import { useCourse } from "../lib/course";

export default function Home() {
  const { course } = useCourse();
  return (
    <section>
      <h1>Home</h1>
      <ImportDropzone course={course} />
    </section>
  );
}
