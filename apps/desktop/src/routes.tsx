import type { RouteObject } from "react-router-dom";

import App from "./App";
import Cards from "./pages/Cards";
import Chat from "./pages/Chat";
import Deadlines from "./pages/Deadlines";
import Home from "./pages/Home";
import Repos from "./pages/Repos";
import Settings from "./pages/Settings";
import Sources from "./pages/Sources";

export const navItems = [
  { path: "/", label: "Today" },
  { path: "/sources", label: "Sources" },
  { path: "/chat", label: "Ask" },
  { path: "/cards", label: "Cards" },
  { path: "/deadlines", label: "Deadlines" },
  { path: "/repos", label: "Repos" },
  { path: "/settings", label: "Settings" },
] as const;

export const appRoutes: RouteObject[] = [
  {
    path: "/",
    element: <App />,
    children: [
      { index: true, element: <Home /> },
      { path: "sources", element: <Sources /> },
      { path: "chat", element: <Chat /> },
      { path: "cards", element: <Cards /> },
      { path: "deadlines", element: <Deadlines /> },
      { path: "repos", element: <Repos /> },
      { path: "settings", element: <Settings /> },
    ],
  },
];
