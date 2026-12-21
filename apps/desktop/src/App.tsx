import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Outlet } from "react-router-dom";

import CoursePicker from "./components/CoursePicker";
import FirstRun from "./components/FirstRun";
import Sidebar from "./components/Sidebar";
import SidecarStatus from "./components/SidecarStatus";
import { CourseProvider } from "./lib/course";
import { getSidecarInfo, type SidecarInfo } from "./lib/sidecar";

const POLL_MS = 2000;

export default function App() {
  const info = useQuery({
    queryKey: ["sidecar-info"],
    queryFn: getSidecarInfo,
    refetchInterval: POLL_MS,
    retry: false,
  });
  const current = info.data;
  const [setup, setSetup] = useState<Extract<
    SidecarInfo,
    { state: "setup" }
  > | null>(null);
  if (current?.state === "setup" && setup !== current) {
    setSetup(current);
  } else if (current?.state === "ready" && setup) {
    setSetup(null);
  }
  const pending = current?.state === "setup" ? current : setup;
  if (pending && current?.state !== "ready") {
    return (
      <FirstRun
        uv={pending.uv}
        install={pending.install}
        busy={current?.state === "starting"}
        failure={current?.state === "failed" ? current.message : null}
      />
    );
  }

  return (
    <CourseProvider>
      <div className="shell">
        <Sidebar />
        <div className="main">
          <header className="header">
            <SidecarStatus />
            <CoursePicker />
          </header>
          <main className="content" id="content" tabIndex={-1}>
            <Outlet />
          </main>
        </div>
      </div>
    </CourseProvider>
  );
}
