import { invoke } from "@tauri-apps/api/core";
import { z } from "zod";

const sidecarInfoSchema = z.discriminatedUnion("state", [
  z.object({ state: z.literal("starting") }),
  z.object({ state: z.literal("ready"), port: z.number().int(), token: z.string() }),
  z.object({ state: z.literal("failed"), message: z.string() }),
]);

export type SidecarInfo = z.infer<typeof sidecarInfoSchema>;

export async function getSidecarInfo(): Promise<SidecarInfo> {
  return sidecarInfoSchema.parse(await invoke("sidecar_info"));
}

export async function restartSidecar(): Promise<void> {
  await invoke("sidecar_restart");
}
