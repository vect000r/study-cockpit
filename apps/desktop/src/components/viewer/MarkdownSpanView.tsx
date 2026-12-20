import { useEffect, useRef } from "react";

export function findSpan(text: string, quote: string): [number, number] | null {
  const words = quote.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) {
    return null;
  }
  const pattern = words.map((word) => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("\\s+");
  const match = new RegExp(pattern).exec(text);
  return match ? [match.index, match.index + match[0].length] : null;
}

export default function MarkdownSpanView({ text, quote }: { text: string; quote: string }) {
  const mark = useRef<HTMLElement>(null);
  const span = findSpan(text, quote);
  useEffect(() => {
    mark.current?.scrollIntoView?.({ block: "center" });
  }, [text, quote]);
  if (!span) {
    return <pre className="markdown-view">{text}</pre>;
  }
  return (
    <pre className="markdown-view">
      {text.slice(0, span[0])}
      <mark ref={mark}>{text.slice(span[0], span[1])}</mark>
      {text.slice(span[1])}
    </pre>
  );
}
