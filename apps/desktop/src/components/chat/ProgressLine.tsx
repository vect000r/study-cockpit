const LABELS: Record<string, string> = {
  started: "Searching notes…",
  tool: "Reading passage…",
  drafting: "Drafting…",
};

export default function ProgressLine({ kind }: { kind: string }) {
  return <p className="progress">{LABELS[kind] ?? "Working…"}</p>;
}
