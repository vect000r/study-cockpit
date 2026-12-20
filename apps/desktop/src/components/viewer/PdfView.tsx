import { GlobalWorkerOptions, getDocument, type PDFDocumentProxy } from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { useEffect, useRef, useState } from "react";

import type { Citation } from "../../lib/schemas";
import HighlightLayer from "./HighlightLayer";

GlobalWorkerOptions.workerSrc = workerUrl;

interface Props {
  data: ArrayBuffer;
  page: number;
  locations: Citation["locations"];
  scale: number;
  onPages: (count: number) => void;
}

function PdfPage({ pdf, number, scale, boxes }: { pdf: PDFDocumentProxy; number: number; scale: number; boxes: number[][] }) {
  const holder = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [visible, setVisible] = useState(false);
  const [size, setSize] = useState({ width: 612 * scale, height: 792 * scale });

  useEffect(() => {
    const watcher = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), {
      rootMargin: "400px",
    });
    if (holder.current) {
      watcher.observe(holder.current);
    }
    return () => watcher.disconnect();
  }, []);

  useEffect(() => {
    if (!visible) {
      return;
    }
    let task: { cancel: () => void; promise: Promise<unknown> } | null = null;
    void pdf.getPage(number).then((page) => {
      const viewport = page.getViewport({ scale });
      setSize({ width: viewport.width, height: viewport.height });
      if (canvas.current) {
        canvas.current.width = viewport.width;
        canvas.current.height = viewport.height;
        task = page.render({ canvas: canvas.current, viewport });
        task.promise.catch(() => undefined);
      }
    });
    return () => task?.cancel();
  }, [pdf, number, scale, visible]);

  return (
    <div ref={holder} id={`pdf-page-${number}`} className="pdf-page" style={{ position: "relative", ...size }}>
      {visible && <canvas ref={canvas} />}
      <HighlightLayer boxes={boxes} scale={scale} />
    </div>
  );
}

export default function PdfView({ data, page, locations, scale, onPages }: Props) {
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const loading = getDocument({ data: new Uint8Array(data.slice(0)) });
    void loading.promise.then((loaded) => {
      setPdf(loaded);
      onPages(loaded.numPages);
    });
    return () => void loading.destroy();
  }, [data, onPages]);

  useEffect(() => {
    container.current?.querySelector(`#pdf-page-${page}`)?.scrollIntoView?.({ block: "start" });
  }, [pdf, page, scale]);

  return (
    <div ref={container} className="pdf-view">
      {pdf &&
        Array.from({ length: pdf.numPages }, (_, index) => index + 1).map((number) => (
          <PdfPage key={number} pdf={pdf} number={number} scale={scale} boxes={locations.filter((entry) => entry.page === number).flatMap((entry) => entry.bboxes)} />
        ))}
    </div>
  );
}
