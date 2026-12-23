import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { z } from "zod";

import { api } from "../lib/api";
import { getSidecarInfo, restartSidecar } from "../lib/sidecar";

const healthSchema = z.object({ status: z.literal("ok"), version: z.string() });

type Status = "starting" | "setup" | "ok" | "failed";

const POLL_MS = 2000;
const READY_POLL_MS = 10_000;

const LABELS: Record<Status, string> = {
  starting: "starting",
  setup: "setting up",
  ok: "ready",
  failed: "offline",
};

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
    refetchInterval: (query) => (query.state.data === "ok" ? READY_POLL_MS : POLL_MS),
    retry: false,
  });
  const restart = useMutation({
    mutationFn: restartSidecar,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["sidecar-status"] }),
  });
  const current: Status = status.isError ? "failed" : (status.data ?? "starting");
  const previous = useRef<Status>(current);

  useEffect(() => {
    if (current === "ok" && previous.current !== "ok") {
      // Queries that ran while the sidecar was still starting failed; load them again.
      void queryClient.invalidateQueries({ predicate: (query) => query.queryKey[0] !== "sidecar-status" });
    }
    previous.current = current;
  }, [current, queryClient]);

  return (
    <div className="sidecar-status" role="status">
      <i className={`dot dot-${current}`} aria-hidden="true" />
      <span>{LABELS[current]}</span>
      {current === "failed" && (
        <button type="button" onClick={() => restart.mutate()} disabled={restart.isPending}>
          Restart
        </button>
      )}
    </div>
  );
}
