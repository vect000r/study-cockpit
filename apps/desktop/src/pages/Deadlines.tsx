import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";

import CalendarPicker from "../components/CalendarPicker";
import DeadlineDialog, {
  type DeadlineInput,
} from "../components/DeadlineDialog";
import DeadlineList from "../components/DeadlineList";
import GoogleConnect from "../components/GoogleConnect";
import { ApiError, api } from "../lib/api";
import { useCourse } from "../lib/course";
import {
  calendarDeadlineSchema,
  deadlinesSchema,
  googleStatusSchema,
  type CalendarDeadline,
} from "../lib/schemas";

export default function Deadlines() {
  const { course } = useCourse();
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<CalendarDeadline | "new" | null>(null);
  const google = useQuery({
    queryKey: ["google-status"],
    queryFn: () => api.get("/google/status", googleStatusSchema),
    retry: false,
  });
  const ready = google.data?.connected === true && google.data.can_write;
  const path = course
    ? `/deadlines?course=${encodeURIComponent(course)}`
    : "/deadlines";
  const rows = useQuery({
    queryKey: ["deadlines", course],
    queryFn: () => api.get(path, deadlinesSchema),
    enabled: ready,
    retry: false,
  });
  const done = async () => {
    setEditing(null);
    await queryClient.invalidateQueries({ queryKey: ["deadlines"] });
  };
  const save = useMutation({
    mutationFn: (input: DeadlineInput) =>
      editing === "new" || editing === null
        ? api.post(
            "/deadlines",
            {
              ...input,
              course,
              timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
            },
            calendarDeadlineSchema,
          )
        : api.patch(`/deadlines/${editing.id}`, input, calendarDeadlineSchema),
    onSuccess: done,
  });
  const remove = useMutation({
    mutationFn: (row: CalendarDeadline) =>
      api.delete(`/deadlines/${row.id}`, z.void()),
    onSuccess: done,
  });
  const failure = [rows, save, remove].find((query) => query.error)?.error;

  return (
    <section>
      <h1>Deadlines</h1>
      <GoogleConnect />
      {google.data?.connected && <CalendarPicker />}
      {ready && (
        <div className="actions">
          <button
            type="button"
            disabled={!course}
            onClick={() => setEditing("new")}
          >
            Add deadline
          </button>
          <button type="button" onClick={() => void rows.refetch()}>
            Refresh
          </button>
        </div>
      )}
      {ready && !course && (
        <p className="empty">Pick a course to add a deadline.</p>
      )}
      {failure && (
        <p role="alert">
          Deadlines failed:{" "}
          {failure instanceof ApiError ? failure.code : "error"}
        </p>
      )}
      {ready && (
        <DeadlineList
          rows={rows.data ?? []}
          now={new Date()}
          onEdit={setEditing}
          onDelete={(row) => remove.mutate(row)}
        />
      )}
      {editing && (
        <DeadlineDialog
          key={editing === "new" ? "new" : editing.id}
          existing={editing === "new" ? null : editing}
          busy={save.isPending}
          onSave={(input) => save.mutate(input)}
          onClose={() => setEditing(null)}
        />
      )}
    </section>
  );
}
