import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import { z } from "zod";

import GenerateDialog, { type Origin } from "../components/cards/GenerateDialog";
import Composer from "../components/chat/Composer";
import MessageList, { type Turn } from "../components/chat/MessageList";
import ScopeToggle from "../components/chat/ScopeToggle";
import SourcePane from "../components/viewer/SourcePane";
import { ApiError, api } from "../lib/api";
import { useCourse } from "../lib/course";
import {
  configSchema,
  setupStatusSchema,
  type ChatEvent,
  type Citation,
} from "../lib/schemas";
import { streamChat } from "../lib/sse";

const FIXED_MESSAGES: Record<string, string> = {
  usage_limit:
    "Your Claude plan limit is reached. Wait, or switch to your own API key in Settings.",
  rate_limited: "Too many runs this hour.",
  not_signed_in: "Claude Code is not signed in. Run `claude` in a terminal and log in.",
  cancelled: "Cancelled.",
  timeout: "The answer took too long and was stopped.",
  busy: "A question is already running in this chat.",
  vault_missing: "Pick a vault folder in Settings first.",
};

export default function Chat() {
  const { course } = useCourse();
  const [cardTarget, setCardTarget] = useState<{ course: string; origin: Origin } | null>(null);
  const config = useQuery({
    queryKey: ["config"],
    queryFn: () => api.get("/config", configSchema),
    retry: false,
  });
  const setup = useQuery({
    queryKey: ["setup-status"],
    queryFn: () => api.get("/setup/status", setupStatusSchema),
    retry: false,
  });
  const location = useLocation();
  const [chosen, setChosen] = useState<boolean | null>(
    (location.state as { everything?: boolean } | null)?.everything ?? null,
  );
  const [turns, setTurns] = useState<Turn[]>([]);
  const [running, setRunning] = useState(false);
  const [opened, setOpened] = useState<Citation | null>(null);
  const chatId = useRef<string | null>(null);
  const controller = useRef<AbortController | null>(null);
  const everything = chosen ?? config.data?.search_everything ?? false;

  function errorText(code: string): string {
    if (code === "claude_missing") {
      const hint = setup.data?.find((item) => item.id === "claude")?.hint;
      return hint ?? "Claude Code is not installed.";
    }
    return FIXED_MESSAGES[code] ?? `Something went wrong (${code}).`;
  }

  function update(id: number, change: Partial<Turn>) {
    setTurns((all) => all.map((turn) => (turn.id === id ? { ...turn, ...change } : turn)));
  }

  function handle(id: number, event: ChatEvent) {
    if (event.event === "progress") {
      if (event.data.chat_id) {
        chatId.current = event.data.chat_id;
      }
      update(id, { progress: event.data.kind });
    } else if (event.event === "answer") {
      chatId.current = event.data.chat_id;
      update(id, { result: event.data.result });
    } else {
      update(id, { errorCode: event.data.code });
    }
  }

  async function send(message: string) {
    const id = turns.length;
    setTurns([...turns, { id, question: message, progress: "started", result: null, errorCode: null }]);
    setOpened(null);
    setRunning(true);
    controller.current = new AbortController();
    try {
      await streamChat(
        {
          course: everything ? null : course,
          search_everything: everything,
          message,
          chat_id: chatId.current,
        },
        (event) => handle(id, event),
        controller.current.signal,
      );
    } catch (error) {
      const busy = error instanceof ApiError && error.status === 409;
      const aborted = error instanceof DOMException && error.name === "AbortError";
      update(id, { errorCode: aborted ? "cancelled" : busy ? "busy" : "network" });
    } finally {
      setRunning(false);
    }
  }

  async function cancel() {
    if (chatId.current) {
      await api
        .post(`/chat/${chatId.current}/cancel`, {}, z.object({ cancelled: z.boolean() }))
        .catch(() => undefined);
    }
    controller.current?.abort();
  }

  return (
    <div className="chat-split">
      <section className="chat">
        <h1>Chat</h1>
        <ScopeToggle everything={everything} course={course} onChange={setChosen} />
        {turns.length === 0 && <p className="empty">Ask questions about your sources here.</p>}
        <MessageList
          turns={turns}
          errorText={errorText}
          onOpenCitation={setOpened}
          onMakeCards={course ? (ids) => setCardTarget({ course, origin: { chunk_ids: ids } }) : undefined}
        />
        {cardTarget && (
          <GenerateDialog
            course={cardTarget.course}
            origin={cardTarget.origin}
            onClose={() => setCardTarget(null)}
          />
        )}
        <Composer
          running={running}
          disabled={!everything && !course}
          onSend={(message) => void send(message)}
          onCancel={() => void cancel()}
        />
      </section>
      {opened && (
        <SourcePane key={`${opened.chunk_id}:${opened.quote}`} citation={opened}
          onClose={() => setOpened(null)}
          onMakeCards={(sourceCourse, origin) => setCardTarget({ course: sourceCourse, origin })}
        />
      )}
    </div>
  );
}
