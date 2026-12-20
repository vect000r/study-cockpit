import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { ApiError, api } from "../lib/api";
import { modeStateSchema, testResultSchema, type ModeState } from "../lib/schemas";

const MODES = [
  { value: "plan", label: "Claude plan", line: "Uses your Claude plan limits" },
  { value: "api_key", label: "API key", line: "Billed to your API key" },
] as const;

function codeOf(error: unknown): string {
  return error instanceof ApiError ? error.code : "error";
}

export default function ModelModeSettings() {
  const queryClient = useQueryClient();
  const [key, setKey] = useState("");
  const state = useQuery({
    queryKey: ["llm-mode"],
    queryFn: () => api.get("/llm/mode", modeStateSchema),
    retry: false,
  });
  const refresh = async (next: ModeState) => {
    queryClient.setQueryData(["llm-mode"], next);
    await queryClient.invalidateQueries({ queryKey: ["config"] });
  };
  const setMode = useMutation({
    mutationFn: (mode: string) => api.put("/llm/mode", { mode }, modeStateSchema),
    onSuccess: refresh,
  });
  const saveKey = useMutation({
    mutationFn: () => api.put("/llm/api-key", { key }, modeStateSchema),
    onSuccess: async (next) => {
      setKey("");
      await refresh(next);
    },
  });
  const removeKey = useMutation({
    mutationFn: () => api.delete("/llm/api-key", modeStateSchema),
    onSuccess: refresh,
  });
  const test = useMutation({ mutationFn: () => api.post("/llm/test", {}, testResultSchema) });
  const failure = [setMode, saveKey, removeKey].find((mutation) => mutation.isError)?.error;

  if (!state.data) {
    return null;
  }
  return (
    <section aria-label="Model mode">
      <h2>Model mode</h2>
      {MODES.map((option) => (
        <label key={option.value} className="mode-option">
          <input
            type="radio"
            name="llm-mode"
            checked={state.data.mode === option.value}
            onChange={() => setMode.mutate(option.value)}
          />
          <span>{option.label}</span>
          <span className="empty">{option.line}</span>
        </label>
      ))}
      <div className="mode-key">
        <input
          type="password"
          aria-label="API key"
          autoComplete="off"
          placeholder={state.data.key_set ? "Key saved, paste a new one to replace" : "sk-ant-..."}
          value={key}
          onChange={(event) => setKey(event.target.value)}
        />
        <button type="button" disabled={key === ""} onClick={() => saveKey.mutate()}>
          Save key
        </button>
        {state.data.key_set && (
          <button type="button" onClick={() => removeKey.mutate()}>
            Remove key
          </button>
        )}
        <button type="button" disabled={test.isPending} onClick={() => test.mutate()}>
          Test
        </button>
      </div>
      {failure !== undefined && <p role="alert">Could not save: {codeOf(failure)}</p>}
      {test.data && (
        <p role="status">{test.data.ok ? "Test passed" : `Test failed: ${test.data.code}`}</p>
      )}
      {test.isError && <p role="alert">Test failed: {codeOf(test.error)}</p>}
    </section>
  );
}
