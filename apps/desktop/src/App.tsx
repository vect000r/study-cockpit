import { Outlet } from "react-router-dom";

import Sidebar from "./components/Sidebar";
import SidecarStatus from "./components/SidecarStatus";

export default function App() {
  return (
    <div className="shell">
      <Sidebar />
      <div className="main">
        <header className="header">
          <SidecarStatus />
          <label className="course-picker">
            <span>Course</span>
            <select disabled defaultValue="">
              <option value="">No course selected</option>
            </select>
          </label>
        </header>
        <main className="content" id="content" tabIndex={-1}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
