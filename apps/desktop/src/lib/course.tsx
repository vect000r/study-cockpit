import { createContext, useContext, useState, type ReactNode } from "react";

interface CourseState {
  course: string;
  setCourse: (name: string) => void;
}

const CourseContext = createContext<CourseState>({ course: "", setCourse: () => undefined });

export function CourseProvider({ children }: { children: ReactNode }) {
  const [course, setCourse] = useState("");
  return <CourseContext value={{ course, setCourse }}>{children}</CourseContext>;
}

export function useCourse(): CourseState {
  return useContext(CourseContext);
}
