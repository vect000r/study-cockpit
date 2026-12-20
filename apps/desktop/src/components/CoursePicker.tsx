import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";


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
  const list = courses.data ?? [];

  function submit(event: FormEvent) {
    event.preventDefault();
    if (name.trim()) {
      create.mutate(name.trim());
    }
  }

  return (
    <div className="course-picker">
      <label>
        <span>Course</span>
        <select
          value={selected}
          disabled={list.length === 0}
          onChange={(event) => setSelected(event.target.value)}
        >
          <option value="">{list.length === 0 ? "No course selected" : "Choose a course"}</option>
          {list.map((course) => (
            <option key={course.name} value={course.name}>
              {course.title}
            </option>
          ))}
        </select>
      </label>
      <button type="button" onClick={() => setCreating(true)}>
        New course
      </button>
      {creating && (
        <div role="dialog" aria-modal="true" aria-label="New course" className="dialog">
          <form onSubmit={submit}>
            <label>
              <span>Course name</span>
              <input value={name} onChange={(event) => setName(event.target.value)} autoFocus />
            </label>
            {create.isError && <p role="alert">Could not create the course.</p>}
            <button type="submit" disabled={create.isPending}>
              Create
            </button>
            <button type="button" onClick={() => setCreating(false)}>
              Cancel
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
