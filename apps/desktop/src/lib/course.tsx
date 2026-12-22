import { createContext, useContext, useState, type ReactNode } from "react";

interface CourseState {
  course: string;
  setCourse: (name: string) => void;
}

const KEY = "study-cockpit.course";

const CourseContext = createContext<CourseState>({ course: "", setCourse: () => undefined });

function readSaved(): string {
  try {
    return localStorage.getItem(KEY) ?? "";
  } catch {
    return "";
  }
}

export function CourseProvider({ children }: { children: ReactNode }) {
  const [course, setState] = useState(readSaved);
  function setCourse(name: string) {
    setState(name);
    try {
      localStorage.setItem(KEY, name);
    } catch {
      // Storage can be unavailable; the choice still holds for this session.
    }
  }
  return <CourseContext value={{ course, setCourse }}>{children}</CourseContext>;
}

export function useCourse(): CourseState {
  return useContext(CourseContext);
}
