import type { CalendarDeadline } from "./schemas";

const DAY_MS = 86_400_000;

export interface DeadlineGroup {
  key: "this-week" | "next-week" | "later";
  label: string;
  rows: CalendarDeadline[];
}

function startOfDay(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

export function startOf(row: CalendarDeadline): Date {
  if (!row.all_day) {
    return new Date(row.start);
  }
  const [year, month, day] = row.start.split("-").map(Number);
  return new Date(year, month - 1, day);
}

export function daysLeft(row: CalendarDeadline, now: Date): number {
  return Math.round(
    (startOfDay(startOf(row)).getTime() - startOfDay(now).getTime()) / DAY_MS,
  );
}

export function daysLabel(days: number): string {
  if (days <= 0) {
    return "today";
  }
  return days === 1 ? "1 day left" : `${days} days left`;
}

export function groupDeadlines(
  rows: CalendarDeadline[],
  now: Date,
): DeadlineGroup[] {
  const monday = startOfDay(now);
  monday.setDate(monday.getDate() - ((monday.getDay() + 6) % 7));
  const nextMonday = new Date(
    monday.getFullYear(),
    monday.getMonth(),
    monday.getDate() + 7,
  );
  const afterNext = new Date(
    monday.getFullYear(),
    monday.getMonth(),
    monday.getDate() + 14,
  );
  const groups: DeadlineGroup[] = [
    { key: "this-week", label: "This week", rows: [] },
    { key: "next-week", label: "Next week", rows: [] },
    { key: "later", label: "Later", rows: [] },
  ];
  for (const row of rows) {
    const start = startOf(row);
    const index = start < nextMonday ? 0 : start < afterNext ? 1 : 2;
    groups[index].rows.push(row);
  }
  return groups.filter((group) => group.rows.length > 0);
}
