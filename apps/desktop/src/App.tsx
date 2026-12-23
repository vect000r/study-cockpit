import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Outlet } from "react-router-dom";

import FirstRun from "./components/FirstRun";
import ImportTray from "./components/ImportTray";
import TopBar from "./components/TopBar";
import { CourseProvider } from "./lib/course";
import { getSidecarInfo, type SidecarInfo } from "./lib/sidecar";

const POLL_MS = 2000;
const READY_POLL_MS = 10_000;

export default function App() {
  const info = useQuery({
    queryKey: ["sidecar-info"],
    queryFn: getSidecarInfo,
    refetchInterval: (query) => (query.state.data?.state === "ready" ? READY_POLL_MS : POLL_MS),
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
        <TopBar />
        <main className="content" id="content" tabIndex={-1}>
          <Outlet />
        </main>
        <ImportTray />
      </div>
    </CourseProvider>
  );
}
