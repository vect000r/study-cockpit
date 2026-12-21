import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";

import { api } from "../lib/api";
import { getSidecarInfo, restartSidecar } from "../lib/sidecar";

const healthSchema = z.object({ status: z.literal("ok"), version: z.string() });

type Status = "starting" | "setup" | "ok" | "failed";

const POLL_MS = 2000;

async function readStatus(): Promise<Status> {
  const info = await getSidecarInfo();
  if (info.state !== "ready") {
    return info.state;
  }
  try {
    await api.get("/health", healthSchema);
    return "ok";
  } catch {
    return "failed";
  }
}

export default function SidecarStatus() {
  const queryClient = useQueryClient();
  const status = useQuery({
    queryKey: ["sidecar-status"],
    queryFn: readStatus,
    refetchInterval: POLL_MS,
    retry: false,
  });
  const restart = useMutation({
    mutationFn: restartSidecar,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["sidecar-status"] }),
  });
  const current: Status = status.isError ? "failed" : (status.data ?? "starting");

  return (
    <div className="sidecar-status" role="status">
      <span className={`pill pill-${current}`}>sidecar {current}</span>
      {current === "failed" && (
        <button type="button" onClick={() => restart.mutate()} disabled={restart.isPending}>
          Restart
        </button>
      )}
    </div>
  );
}
