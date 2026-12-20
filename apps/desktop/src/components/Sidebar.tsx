import { NavLink } from "react-router-dom";

import { navItems } from "../routes";

export default function Sidebar() {
  return (
    <nav className="sidebar" aria-label="Main">
      <div className="brand">Study Cockpit</div>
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
  );
}
