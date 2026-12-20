import { useQuery } from "@tanstack/react-query";
import { z } from "zod";

import { api } from "../../lib/api";
import { ankiStatusSchema, cardRecordSchema } from "../../lib/schemas";

const cardsSchema = z.array(cardRecordSchema);

export default function CardTable({ course, refreshKey }: { course: string; refreshKey: number }) {
  const cards = useQuery({
    queryKey: ["cards", course, refreshKey],
    queryFn: () => api.get(`/cards?course=${encodeURIComponent(course)}`, cardsSchema),
    enabled: course !== "",
    retry: false,
  });
  const status = useQuery({
    queryKey: ["anki-status", course, refreshKey],
    queryFn: () => api.get(`/anki/status?course=${encodeURIComponent(course)}`, ankiStatusSchema),
    enabled: course !== "",
    retry: false,
  });
  const syncedAt = status.data?.synced_at ?? null;
  if (!course) {
    return <p className="empty">Pick a course to see its cards.</p>;
  }
  if (cards.isError) {
    return <p role="alert">Could not load the cards.</p>;
  }
  const list = cards.data ?? [];
  if (list.length === 0) {
    return <p className="empty">No cards yet. Make some from a source.</p>;
  }
  const decks = [...new Set(list.map((card) => card.deck))];
  return (
    <div className="decks">
      {decks.map((deck) => (
        <table key={deck} aria-label={deck}>
          <caption>{deck}</caption>
          <thead>
            <tr>
              <th>Front</th>
              <th>Back</th>
              <th>Source</th>
              <th>Anki</th>
            </tr>
          </thead>
          <tbody>
            {list
              .filter((card) => card.deck === deck)
              .map((card, index) => (
                <tr key={card.id ?? `${deck}-${index}`}>
                  <td>{card.front}</td>
                  <td>{card.back}</td>
                  <td>{card.source ? `${card.source.title} p. ${card.source.page}` : ""}</td>
                  <td>{syncedAt ? `last sync ${syncedAt.slice(0, 10)}` : "not synced"}</td>
                </tr>
              ))}
          </tbody>
        </table>
      ))}
    </div>
  );
}
