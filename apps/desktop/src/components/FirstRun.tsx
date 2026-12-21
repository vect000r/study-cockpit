import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import {
  onBootstrapProgress,
  restartSidecar,
  runBootstrap,
} from "../lib/sidecar";

const MAX_LINES = 200;

interface Props {
  uv: boolean;
  install: string;
  busy: boolean;
  failure: string | null;
}

export default function FirstRun({ uv, install, busy, failure }: Props) {
  const queryClient = useQueryClient();
  const [lines, setLines] = useState<string[]>([]);
  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: ["sidecar-info"] });
  const recheck = useMutation({
    mutationFn: restartSidecar,
    onSuccess: refresh,
  });
  const setup = useMutation({ mutationFn: runBootstrap, onSuccess: refresh });

  useEffect(() => {
    const unlisten = onBootstrapProgress((line) =>
      setLines((previous) => [...previous, line].slice(-MAX_LINES)),
    );
    return () => {
      void unlisten.then((stop) => stop());
    };
  }, []);

  return (
    <main className="first-run" aria-label="First run setup">
      <h1>Set up Study Cockpit</h1>
      {failure && <p role="alert">Setup failed: {failure}</p>}
      {uv ? (
        <section>
          <p>
            The app needs to install its Python tools once. This can take a few
            minutes.
          </p>
          <button
            type="button"
            onClick={() => setup.mutate()}
            disabled={setup.isPending || busy}
          >
            {failure ? "Try again" : "Install tools"}
          </button>
          {lines.length > 0 && (
            <pre role="log" aria-label="Setup progress">
              {lines.join("\n")}
            </pre>
          )}
        </section>
      ) : (
        <section>
          <p>
            Study Cockpit needs uv, a small Python tool installer. Run this in a
            terminal:
          </p>
          <pre>
            <code>{install}</code>
          </pre>
          <button
            type="button"
            onClick={() => recheck.mutate()}
            disabled={recheck.isPending}
          >
            Check again
          </button>
        </section>
      )}
    </main>
  );
}
