import { useQuery } from "@tanstack/react-query";

import { api } from "../lib/api";
import { setupStatusSchema } from "../lib/schemas";

const LABELS: Record<string, string> = {
  vault: "Vault folder",
  claude: "Claude Code",
  anki: "Anki",
  gh: "GitHub CLI",
  models: "Local models",
};

export default function SetupChecklist() {
  const status = useQuery({
    queryKey: ["setup-status"],
    queryFn: () => api.get("/setup/status", setupStatusSchema),
    retry: false,
  });

  return (
    <section aria-labelledby="setup-heading">
      <h2 id="setup-heading">Setup checks</h2>
      {status.isError && <p role="alert">Could not run the checks.</p>}
      <ul className="checklist">
        {status.data?.map((item) => (
          <li key={item.id} className={item.ok ? "check-ok" : "check-missing"}>
            <strong>{LABELS[item.id] ?? item.id}</strong>
            <span className="check-state">{item.ok ? "Ready" : "Needs attention"}</span>
            <span>{item.detail}</span>
            {item.info && <span className="check-info">{item.info}</span>}
            {!item.ok && item.hint && <span className="check-hint">{item.hint}</span>}
          </li>
        ))}
      </ul>
      <button type="button" onClick={() => status.refetch()} disabled={status.isFetching}>
        Re-check
      </button>
    </section>
  );
}
