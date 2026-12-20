import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError, api } from "../lib/api";
import { calendarItemsSchema } from "../lib/schemas";
import { z } from "zod";

const connectSchema = z.object({ auth_url: z.string() });

export default function CalendarPicker() {
  const queryClient = useQueryClient();
  const calendars = useQuery({
    queryKey: ["calendars"],
    queryFn: () => api.get("/calendars", calendarItemsSchema),
    retry: false,
  });
  const select = useMutation({
    mutationFn: (ids: string[]) => api.put("/calendars/selection", { ids }, calendarItemsSchema),
    onSuccess: async (items) => {
      queryClient.setQueryData(["calendars"], items);
      await queryClient.invalidateQueries({ queryKey: ["deadlines"] });
    },
  });
  const reconnect = useMutation({
    mutationFn: () => api.post("/google/connect", {}, connectSchema),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["google-status"] }),
  });

  const code = calendars.error instanceof ApiError ? calendars.error.code : null;
  if (code === "scope_missing" || code === "reauthorize") {
    return (
      <section aria-label="Calendars to show">
        <p>Google needs read access to your calendars.</p>
        <button type="button" onClick={() => reconnect.mutate()}>
          Reconnect Google
        </button>
      </section>
    );
  }
  if (calendars.error) {
    return <p role="alert">Calendars failed: {code ?? "error"}</p>;
  }
  const items = calendars.data ?? [];
  const toggle = (id: string, on: boolean) => {
    const ids = items
      .filter((item) => (item.id === id ? on : item.selected))
      .map((item) => item.id);
    select.mutate(ids);
  };
  return (
    <section aria-label="Calendars to show">
      <h2>Calendars to show</h2>
      <ul>
        {items.map((item) => (
          <li key={item.id}>
            <label>
              <input
                type="checkbox"
                checked={item.selected}
                disabled={select.isPending}
                onChange={(event) => toggle(item.id, event.target.checked)}
              />{" "}
              <span aria-hidden="true" style={{ color: item.color ?? "inherit" }}>
                ●
              </span>{" "}
              {item.summary}
            </label>
          </li>
        ))}
      </ul>
    </section>
  );
}
