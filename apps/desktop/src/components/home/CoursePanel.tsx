import type { ReactNode } from "react";
import { Link } from "react-router-dom";

interface Props {
  title: string;
  to: string;
  error: string | null;
  empty: ReactNode;
  children: ReactNode;
  className?: string;
  link?: string;
}

export default function CoursePanel({ title, to, error, empty, children, className, link }: Props) {
  return (
    <section className={className ? `panel card ${className}` : "panel card"} aria-label={title}>
      <div className="panel-head">
        <h2>{title}</h2>
        <Link to={to}>{link ?? "Open"}</Link>
      </div>
      {error ? <p role="alert">Could not load {title.toLowerCase()} ({error}).</p> : (empty ?? children)}
    </section>
  );
}
