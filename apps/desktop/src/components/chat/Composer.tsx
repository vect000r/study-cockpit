import { useState, type KeyboardEvent } from "react";

interface Props {
  running: boolean;
  disabled: boolean;
  onSend: (message: string) => void;
  onCancel: () => void;
}

export default function Composer({ running, disabled, onSend, onCancel }: Props) {
  const [text, setText] = useState("");

  function submit() {
    const message = text.trim();
    if (message && !running && !disabled) {
      onSend(message);
      setText("");
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <div className="composer">
      <textarea
        aria-label="Question"
        rows={3}
        value={text}
        maxLength={8000}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={onKeyDown}
      />
      {running ? (
        <button type="button" onClick={onCancel}>
          Cancel
        </button>
      ) : (
        <button type="button" onClick={submit} disabled={disabled || !text.trim()}>
          Send
        </button>
      )}
    </div>
  );
}
