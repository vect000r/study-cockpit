import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router-dom";

import { readTheme, resolveTheme } from "./lib/theme";
import { appRoutes } from "./routes";
import "./styles/fonts.css";
import "./styles/app.css";

document.documentElement.dataset.theme = resolveTheme(readTheme());

const queryClient = new QueryClient();
const router = createBrowserRouter(appRoutes);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
);
