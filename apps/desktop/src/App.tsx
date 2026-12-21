import { useQuery } from "@tanstack/react-query";
import { Outlet } from "react-router-dom";

import CoursePicker from "./components/CoursePicker";
import FirstRun from "./components/FirstRun";
import Sidebar from "./components/Sidebar";
import SidecarStatus from "./components/SidecarStatus";
import { CourseProvider } from "./lib/course";
import { getSidecarInfo } from "./lib/sidecar";

const POLL_MS = 2000;

export default function App() {
  const info = useQuery({
    queryKey: ["sidecar-info"],
    queryFn: getSidecarInfo,
    refetchInterval: POLL_MS,
    retry: false,
  });
  if (info.data?.state === "setup") {
    return <FirstRun uv={info.data.uv} install={info.data.install} />;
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
