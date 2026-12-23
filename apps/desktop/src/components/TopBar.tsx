import { NavLink } from "react-router-dom";

import { navItems } from "../routes";
import CoursePicker from "./CoursePicker";
import SidecarStatus from "./SidecarStatus";
import ThemeToggle from "./ThemeToggle";

export default function TopBar() {
  return (
    <header className="topbar">
      <div className="brand">Study Cockpit</div>
      <CoursePicker />
      <div className="spacer" />
      <nav className="nav" aria-label="Main">
        <ul>
          {navItems.map((item) => (
            <li key={item.path}>
              <NavLink to={item.path} end={item.path === "/"}>
                {item.label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <SidecarStatus />
      <ThemeToggle />
    </header>
  );
}
