import { useState } from "react";

import { useCourse } from "../lib/course";
import ImportDropzone from "./ImportDropzone";
import JobList from "./JobList";

export default function ImportTray() {
  const { course } = useCourse();
  const [open, setOpen] = useState(false);
  return (
    <aside className={open ? "import-tray open" : "import-tray"} aria-label="Import">
      <button type="button" className="tray-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
        Import files
      </button>
      <div className="tray-body" hidden={!open}>
        <ImportDropzone course={course} />
      </div>
      <JobList course={course} />
    </aside>
  );
}
