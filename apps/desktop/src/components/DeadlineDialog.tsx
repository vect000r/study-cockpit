import { useState, type FormEvent } from "react";

import type { CalendarDeadline } from "../lib/schemas";

export interface DeadlineInput {
  title: string;
  due: string;
  all_day: boolean;
}

interface Props {
  existing: CalendarDeadline | null;
  onSave: (input: DeadlineInput) => void;
  onClose: () => void;
  busy: boolean;
}

function initialDue(existing: CalendarDeadline | null): string {
  if (!existing) {
    return "";
  }
  if (existing.all_day) {
    return existing.start;
  }
  const local = new Date(existing.start);
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${local.getFullYear()}-${pad(local.getMonth() + 1)}-${pad(local.getDate())}T${pad(local.getHours())}:${pad(local.getMinutes())}`;
}

export default function DeadlineDialog({ existing, onSave, onClose, busy }: Props) {
  const [title, setTitle] = useState(existing?.title ?? "");
  const [allDay, setAllDay] = useState(existing?.all_day ?? true);
  const [due, setDue] = useState(initialDue(existing));
  const valid = title.trim() !== "" && due !== "";

  function submit(event: FormEvent) {
    event.preventDefault();
    if (valid) {
      onSave({ title: title.trim(), due, all_day: allDay });
    }
  }

  return (
    <form role="dialog" aria-label="Deadline" className="dialog" onSubmit={submit}>
      <label>
        <span>Title</span>
        <input value={title} onChange={(event) => setTitle(event.target.value)} />
      </label>
      <label>
        <input
          type="checkbox"
          checked={allDay}
          onChange={(event) => {
            setAllDay(event.target.checked);
            setDue("");
          }}
        />
        <span>All day</span>
      </label>
      <label>
        <span>Due</span>
        <input
          type={allDay ? "date" : "datetime-local"}
          value={due}
          onChange={(event) => setDue(event.target.value)}
        />
      </label>
      <button type="submit" disabled={!valid || busy}>
        Save
      </button>
      <button type="button" onClick={onClose}>
        Cancel
      </button>
    </form>
  );
}
