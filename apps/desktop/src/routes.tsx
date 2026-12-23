import { lazy, Suspense, type ReactNode } from "react";
import type { RouteObject } from "react-router-dom";

import App from "./App";
const Cards = lazy(() => import("./pages/Cards"));
const Chat = lazy(() => import("./pages/Chat"));
const Deadlines = lazy(() => import("./pages/Deadlines"));
import Home from "./pages/Home";
const Repos = lazy(() => import("./pages/Repos"));
const Settings = lazy(() => import("./pages/Settings"));
const Sources = lazy(() => import("./pages/Sources"));

function page(element: ReactNode) {
  return <Suspense fallback={<p className="empty">Loading…</p>}>{element}</Suspense>;
}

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
      { path: "sources", element: page(<Sources />) },
      { path: "chat", element: page(<Chat />) },
      { path: "cards", element: page(<Cards />) },
      { path: "deadlines", element: page(<Deadlines />) },
      { path: "repos", element: page(<Repos />) },
      { path: "settings", element: page(<Settings />) },
    ],
  },
];
