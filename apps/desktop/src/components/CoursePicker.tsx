import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";

import { api } from "../lib/api";
import { useCourse } from "../lib/course";
import { courseSchema, coursesSchema } from "../lib/schemas";

export default function CoursePicker() {
  const queryClient = useQueryClient();
  const { course: selected, setCourse: setSelected } = useCourse();
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const courses = useQuery({
    queryKey: ["courses"],
    queryFn: () => api.get("/courses", coursesSchema),
    retry: false,
  });
  const create = useMutation({
    mutationFn: (courseName: string) => api.post("/courses", { name: courseName }, courseSchema),
    onSuccess: async (course) => {
      await queryClient.invalidateQueries({ queryKey: ["courses"] });
      setSelected(course.name);
      setName("");
      setCreating(false);
    },
  });
  const list = courses.data;

  useEffect(() => {
    if (list && list.length > 0 && !list.some((course) => course.name === selected)) {
      setSelected(list[0].name);
    }
  }, [list, selected, setSelected]);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (name.trim()) {
      create.mutate(name.trim());
    }
  }

  return (
    <div className="course-picker">
      {list && list.length > 0 ? (
        <div className="seg" role="radiogroup" aria-label="Course">
          {list.map((course) => (
            <button
              key={course.name}
              type="button"
              role="radio"
              aria-checked={course.name === selected}
              className={course.name === selected ? "on" : undefined}
              onClick={() => setSelected(course.name)}
            >
              {course.title}
            </button>
          ))}
        </div>
      ) : (
        <span className="hint">No courses yet</span>
      )}
      <button type="button" className="icon-button" aria-label="New course" title="New course" onClick={() => setCreating(true)}>
        +
      </button>
      {creating && (
        <div className="backdrop">
          <div role="dialog" aria-modal="true" aria-label="New course" className="dialog">
            <form onSubmit={submit}>
              <h2>New course</h2>
              <label className="field">
                <span>Course name</span>
                <input value={name} onChange={(event) => setName(event.target.value)} autoFocus />
              </label>
              {create.isError && <p role="alert">Could not create the course.</p>}
              <div className="actions">
                <button type="submit" className="primary" disabled={create.isPending}>
                  Create
                </button>
                <button type="button" onClick={() => setCreating(false)}>
                  Cancel
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
