import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { open } from "@tauri-apps/plugin-dialog";

import ModelModeSettings from "../components/ModelModeSettings";
import SetupChecklist from "../components/SetupChecklist";
import { api } from "../lib/api";
import { configSchema, type Config } from "../lib/schemas";

export default function Settings() {
  const queryClient = useQueryClient();
  const config = useQuery({
    queryKey: ["config"],
    queryFn: () => api.get("/config", configSchema),
    retry: false,
  });
  const save = useMutation({
    mutationFn: (next: Config) => api.put("/config", next, configSchema),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["config"] });
      await queryClient.invalidateQueries({ queryKey: ["courses"] });
      await queryClient.invalidateQueries({ queryKey: ["setup-status"] });
    },
  });
  const current = config.data;

  async function pickVault() {
    const chosen = await open({ directory: true, multiple: false });
    if (current && typeof chosen === "string") {
      save.mutate({ ...current, vault_path: chosen });
    }
  }

  return (
    <section>
      <h1>Settings</h1>
      {config.isError && <p role="alert">Could not load the settings.</p>}
      {current && (
        <dl className="settings-list">
          <dt>Vault folder</dt>
          <dd>
            <span>{current.vault_path ?? "Not selected"}</span>
            <button type="button" onClick={pickVault}>
              Choose folder
            </button>
          </dd>
          <dt>Courses folder</dt>
          <dd>{current.courses_dir}</dd>
          <dt>Embedding model</dt>
          <dd>{current.embedding_model}</dd>
          <dt>Search everything by default</dt>
          <dd>
            <input
              type="checkbox"
              aria-label="Search everything by default"
              checked={current.search_everything}
              onChange={(event) => save.mutate({ ...current, search_everything: event.target.checked })}
            />
          </dd>
        </dl>
      )}
      {save.isError && <p role="alert">Could not save the settings.</p>}
      <ModelModeSettings />
      <SetupChecklist />
    </section>
  );
}
