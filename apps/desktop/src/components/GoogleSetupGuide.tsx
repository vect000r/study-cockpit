import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { ApiError, api } from "../lib/api";
import { googleStatusSchema, type GoogleStatus } from "../lib/schemas";

const STEPS = [
  "Create a project in the Google Cloud console.",
  "Enable the Google Calendar API for it.",
  "Set the audience to Personal.",
  "Create an OAuth client of type Desktop app.",
  "Paste the client ID and client secret below.",
];

export default function GoogleSetupGuide({
  onSaved,
}: {
  onSaved: (status: GoogleStatus) => void;
}) {
  const [clientId, setClientId] = useState("");
  const [clientSecret, setClientSecret] = useState("");
  const save = useMutation({
    mutationFn: () =>
      api.post(
        "/google/client",
        { client_id: clientId, client_secret: clientSecret },
        googleStatusSchema,
      ),
    onSuccess: (status) => {
      setClientSecret("");
      onSaved(status);
    },
  });
  const rejected = save.error instanceof ApiError ? save.error.code : "error";

  return (
    <section aria-label="Google setup">
      <h2>Set up Google</h2>
      <ol>
        {STEPS.map((step) => (
          <li key={step}>{step}</li>
        ))}
      </ol>
      <input
        aria-label="Client ID"
        autoComplete="off"
        value={clientId}
        onChange={(event) => setClientId(event.target.value)}
      />
      <input
        type="password"
        aria-label="Client secret"
        autoComplete="off"
        value={clientSecret}
        onChange={(event) => setClientSecret(event.target.value)}
      />
      <button
        type="button"
        disabled={clientId === "" || clientSecret === "" || save.isPending}
        onClick={() => save.mutate()}
      >
        Save client
      </button>
      {save.isError && <p role="alert">Could not save: {rejected}</p>}
    </section>
  );
}
