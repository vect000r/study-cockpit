import { ApiError, sidecarConnection } from "./api";

export async function fetchSidecar(path: string): Promise<Response> {
  const { baseUrl, token } = await sidecarConnection();
  const response = await fetch(`${baseUrl}${path}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) {
    throw new ApiError(response.status, "error");
  }
  return response;
}

export function docIdOf(chunkId: string): string {
  return chunkId.split(":")[0];
}
