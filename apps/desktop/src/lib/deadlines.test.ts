import { describe, expect, it } from "vitest";

import { daysLabel, daysLeft, groupDeadlines } from "./deadlines";
import type { CalendarDeadline } from "./schemas";

const NOW = new Date(2030, 4, 8, 12, 0);

function row(id: string, start: string, allDay = true): CalendarDeadline {
  return {
    id,
    title: id,
    course: "Physics",
    start,
    all_day: allDay,
    link: null,
    repo_link: null,
  };
}

describe("deadline grouping", () => {
  it("splits rows into this week, next week and later", () => {
    const rows = [
      row("a", "2030-05-08"),
      row("b", "2030-05-12"),
      row("c", "2030-05-13"),
      row("d", "2030-05-19"),
      row("e", "2030-05-20"),
    ];
    const groups = groupDeadlines(rows, NOW);
    expect(groups.map((g) => [g.key, g.rows.map((r) => r.id)])).toEqual([
      ["this-week", ["a", "b"]],
      ["next-week", ["c", "d"]],
      ["later", ["e"]],
    ]);
  });

  it("omits empty groups and places timed rows by local time", () => {
    const groups = groupDeadlines(
      [row("t", new Date(2030, 4, 9, 9).toISOString(), false)],
      NOW,
    );
    expect(groups.map((g) => g.key)).toEqual(["this-week"]);
  });

  it("counts calendar days from the fixed clock", () => {
    expect(daysLeft(row("x", "2030-05-08"), NOW)).toBe(0);
    expect(daysLeft(row("y", "2030-05-11"), NOW)).toBe(3);
    expect(daysLabel(0)).toBe("today");
    expect(daysLabel(1)).toBe("1 day left");
    expect(daysLabel(3)).toBe("3 days left");
  });
});
