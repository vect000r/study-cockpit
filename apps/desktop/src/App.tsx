import { Outlet } from "react-router-dom";

import CoursePicker from "./components/CoursePicker";
import Sidebar from "./components/Sidebar";
import SidecarStatus from "./components/SidecarStatus";
import { CourseProvider } from "./lib/course";

export default function App() {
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
