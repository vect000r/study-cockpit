interface Props {
  everything: boolean;
  course: string;
  onChange: (everything: boolean) => void;
}

export default function ScopeToggle({ everything, course, onChange }: Props) {
  return (
    <label className="scope">
      <input
        type="checkbox"
        checked={everything}
        onChange={(event) => onChange(event.target.checked)}
      />
      Search everything
      {!everything && <span className="scope-course">{course ? ` (${course})` : " (pick a course)"}</span>}
    </label>
  );
}
