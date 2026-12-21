import type { ReactNode } from "react";
import { Link } from "react-router-dom";

interface Props {
  title: string;
  to: string;
  error: string | null;
  empty: ReactNode;
  children: ReactNode;
}

export default function CoursePanel({ title, to, error, empty, children }: Props) {
  return (
    <section className="panel" aria-label={title}>
      <h2>
        <Link to={to}>{title}</Link>
      </h2>
      {error ? <p role="alert">Could not load {title.toLowerCase()} ({error}).</p> : (empty ?? children)}
    </section>
  );
}
