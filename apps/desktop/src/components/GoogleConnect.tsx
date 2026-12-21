import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError, api } from "../lib/api";
import { googleStatusSchema } from "../lib/schemas";
import { z } from "zod";
import GoogleSetupGuide from "./GoogleSetupGuide";

const connectSchema = z.object({ auth_url: z.string() });

export default function GoogleConnect() {
  const queryClient = useQueryClient();
  const status = useQuery({
    queryKey: ["google-status"],
    queryFn: () => api.get("/google/status", googleStatusSchema),
    refetchInterval: (query) => (query.state.data?.connecting ? 2000 : false),
    retry: false,
  });
  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: ["google-status"] });
  const connect = useMutation({
    mutationFn: () => api.post("/google/connect", {}, connectSchema),
    onSuccess: refresh,
  });
  const disconnect = useMutation({
    mutationFn: () => api.post("/google/disconnect", {}, googleStatusSchema),
    onSuccess: refresh,
  });
  const data = status.data;

  if (!data) {
    return null;
  }
  if (!data.client_set) {
    return <GoogleSetupGuide onSaved={() => void refresh()} />;
  }
  const failed =
    data.error ??
    (connect.error instanceof ApiError ? connect.error.code : null);
  return (
    <section aria-label="Google connection">
      {data.connected ? (
        <button type="button" onClick={() => disconnect.mutate()}>
          Disconnect Google
        </button>
      ) : (
        <button
          type="button"
          disabled={data.connecting}
          onClick={() => connect.mutate()}
        >
          {data.connecting ? "Waiting for Google…" : "Connect Google"}
        </button>
      )}
      {failed && <p role="alert">Google sign-in failed: {failed}</p>}
    </section>
  );
}
