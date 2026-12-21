import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { api } from "../../lib/api";
import { setupStatusSchema } from "../../lib/schemas";

export default function SetupBanner() {
  const status = useQuery({
    queryKey: ["setup-status"],
    queryFn: () => api.get("/setup/status", setupStatusSchema),
    retry: false,
  });
  const missing = status.data?.filter((item) => (item.id === "vault" || item.id === "claude") && !item.ok) ?? [];
  if (missing.length === 0) {
    return null;
  }
  return (
    <div role="status" className="banner">
      Finish setup: {missing.map((item) => item.id).join(" and ")} not ready. <Link to="/settings">Open Settings</Link>
    </div>
  );
}
