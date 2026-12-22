"""Lightweight document readers.

PDFs are read from their text layer with pdfium, so a page costs milliseconds.
Pages without a text layer, and large pictures on any page, go through
RapidOCR, a small ONNX OCR model that ships inside its wheel. Office files and
web pages are read with their own small parsers. Nothing here imports torch.
"""

from __future__ import annotations

import io
import re
import statistics
import threading
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from importlib.metadata import version
from pathlib import Path

from cockpit.ingest.models import IngestError, RawBlock, RawDocument
from cockpit.settings import Settings

IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")
MIN_PAGE_CHARS = 30
MIN_PICTURE_SHARE = 0.12
MIN_PICTURE_PIXELS = 120
OCR_SCALE = 2.0
MIN_OCR_SCORE = 0.5
HEADING_RATIO = 1.25
TOP_HEADING_RATIO = 1.6
SKIP_HTML_TAGS = {"script", "style", "noscript", "nav", "footer", "header", "svg", "form"}

_ocr_engine = None
_ocr_lock = threading.Lock()


@dataclass
class Line:
    text: str
    box: list[float]
    size: float = 0.0

    @property
    def height(self) -> float:
        return max(self.box[3] - self.box[1], 1.0)


@dataclass
class Paragraph:
    lines: list[Line] = field(default_factory=list)

    @property
    def text(self) -> str:
        return join_lines(line.text for line in self.lines)

    @property
    def boxes(self) -> list[list[float]]:
        return [line.box for line in self.lines]


def join_lines(lines: Iterable[str]) -> str:
    text = ""
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if text.endswith("-") and line[:1].islower():
            text = text[:-1] + line
        else:
            text = f"{text} {line}" if text else line
    return text


def ocr_engine():
    global _ocr_engine
    with _ocr_lock:
        if _ocr_engine is None:
            from rapidocr import RapidOCR

            _ocr_engine = RapidOCR(params={"Global.log_level": "error", "Global.use_cls": False})
        return _ocr_engine


def ocr_lines(image, scale: float = 1.0, offset: tuple[float, float] = (0.0, 0.0)) -> list[Line]:
    """Read text from a PIL image or encoded bytes; boxes come back in page units."""
    result = ocr_engine()(image)
    if result is None or result.boxes is None or result.txts is None:
        return []
    lines = []
    for points, text, score in zip(result.boxes, result.txts, result.scores, strict=False):
        if score < MIN_OCR_SCORE or not text.strip():
            continue
        xs = [float(point[0]) for point in points]
        ys = [float(point[1]) for point in points]
        box = [
            offset[0] + min(xs) / scale,
            offset[1] + min(ys) / scale,
            offset[0] + max(xs) / scale,
            offset[1] + max(ys) / scale,
        ]
        lines.append(Line(text.strip(), box))
    return lines


def overlaps(box: list[float], other: list[float]) -> bool:
    width = min(box[2], other[2]) - max(box[0], other[0])
    height = min(box[3], other[3]) - max(box[1], other[1])
    if width <= 0 or height <= 0:
        return False
    area = max((box[2] - box[0]) * (box[3] - box[1]), 1.0)
    return width * height / area > 0.3


def group_lines(lines: list[Line]) -> list[Paragraph]:
    """Join lines that sit close together into paragraphs, top to bottom."""
    ordered = sorted(lines, key=lambda line: (round(line.box[1] / 4), line.box[0]))
    paragraphs: list[Paragraph] = []
    current = Paragraph()
    for line in ordered:
        if current.lines:
            last = current.lines[-1]
            gap = line.box[1] - last.box[3]
            size_changed = last.size and line.size and abs(line.size - last.size) > 0.15 * last.size
            far = gap > 0.8 * max(last.height, line.height) or gap < -0.5 * last.height
            if far or size_changed:
                paragraphs.append(current)
                current = Paragraph()
        current.lines.append(line)
    if current.lines:
        paragraphs.append(current)
    return paragraphs


def repeated_keys(keys: list, pages: int) -> set:
    """Pictures placed the same way on many pages are backgrounds or logos."""
    counts: dict = {}
    for key in keys:
        counts[key] = counts.get(key, 0) + 1
    limit = max(3, int(0.3 * pages))
    return {key for key, seen in counts.items() if seen >= limit}


def running_key(text: str) -> str:
    return re.sub(r"[\d\W_]+", "", text).lower()


def drop_running_lines(pages: list[tuple[list[Line], float]]) -> None:
    """Remove page headers and footers: the same line near the edge of many pages."""
    if len(pages) < 3:
        return
    counts: dict[str, int] = {}
    for lines, height in pages:
        seen = set()
        for line in lines:
            if line.box[1] < 0.12 * height or line.box[3] > 0.88 * height:
                key = running_key(line.text)
                if key and key not in seen:
                    seen.add(key)
                    counts[key] = counts.get(key, 0) + 1
    limit = max(3, int(0.4 * len(pages)))
    running = {key for key, seen in counts.items() if seen >= limit}
    for index, (lines, height) in enumerate(pages):
        kept = [
            line
            for line in lines
            if not (
                (line.box[1] < 0.12 * height or line.box[3] > 0.88 * height)
                and running_key(line.text) in running
            )
            and not re.fullmatch(r"\d+(\s*/\s*\d+)?", line.text.strip())
        ]
        pages[index] = (kept, height)


def blocks_from_paragraphs(
    paragraphs: list[Paragraph], page: int | None, body_size: float, keep_boxes: bool
) -> list[RawBlock]:
    blocks = []
    for paragraph in paragraphs:
        text = paragraph.text
        if not text:
            continue
        sizes = [line.size for line in paragraph.lines if line.size]
        size = statistics.median(sizes) if sizes else 0.0
        kind = "text"
        if body_size and size >= HEADING_RATIO * body_size and len(text) < 160:
            level = 1 if size >= TOP_HEADING_RATIO * body_size else 2
            text = f"{'#' * (level + 1)} {text}"
            kind = "section_header"
        elif re.match(r"^[•▪◦●\-\u2013*]\s+", text):
            text = "- " + re.sub(r"^[•▪◦●\-\u2013*]\s+", "", text)
            kind = "list_item"
        blocks.append(
            RawBlock(
                text=text,
                kind=kind,
                page=page,
                bboxes=paragraph.boxes if keep_boxes else [],
            )
        )
    return blocks


class FastConverter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def convert(self, path: Path, ocr: bool) -> RawDocument:
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            return self.pdf(path, ocr)
        if suffix == ".pptx":
            return self.pptx(path)
        if suffix == ".docx":
            return self.docx(path)
        if suffix in (".html", ".htm"):
            return self.html(path)
        if suffix == ".md":
            return self.markdown(path)
        if suffix in IMAGE_SUFFIXES:
            return self.image(path)
        raise IngestError("unsupported_type", "Unsupported file type")

    def parser(self) -> str:
        return f"cockpit-fast {version('cockpit')}"

    # PDF -----------------------------------------------------------------

    def pdf(self, path: Path, ocr: bool) -> RawDocument:
        import pypdfium2 as pdfium

        try:
            document = pdfium.PdfDocument(str(path))
        except pdfium.PdfiumError as error:
            raise IngestError("conversion_failed", f"Could not open PDF: {error}") from error
        import pypdfium2.raw as raw

        try:
            count = len(document)
            if count > self.settings.ingest_max_pages:
                raise IngestError("too_large", "PDF has more pages than the limit")
            scanned = []
            for index in range(count):
                page = document[index]
                width, height = page.get_size()
                textpage = page.get_textpage()
                try:
                    lines = self.text_layer_lines(textpage, height, raw)
                finally:
                    textpage.close()
                pictures = self.large_pictures(page, width, height, raw)
                scanned.append((lines, pictures, height))
                page.close()
            repeated = repeated_keys(
                [key for _, pictures, _ in scanned for key, _ in pictures], count
            )
            pages = []
            for index, (lines, pictures, height) in enumerate(scanned):
                chars = sum(len(line.text) for line in lines)
                if ocr or chars < MIN_PAGE_CHARS:
                    page = document[index]
                    width, _ = page.get_size()
                    found = self.ocr_region(page, (0.0, 0.0, width, height))
                    page.close()
                    lines = found if chars < MIN_PAGE_CHARS else self.merge(lines, found)
                else:
                    fresh = [region for key, region in pictures if key not in repeated]
                    if fresh:
                        page = document[index]
                        for region in fresh:
                            lines = self.merge(lines, self.ocr_region(page, region))
                        page.close()
                pages.append((lines, height))
        finally:
            document.close()
        drop_running_lines(pages)
        sizes = [line.size for lines, _ in pages for line in lines for _ in line.text if line.size]
        body_size = statistics.median(sizes) if sizes else 0.0
        blocks = []
        for number, (lines, _) in enumerate(pages, start=1):
            blocks.extend(blocks_from_paragraphs(group_lines(lines), number, body_size, True))
        return RawDocument(title=None, pages=count, parser=self.parser(), blocks=blocks)

    def text_layer_lines(self, textpage, height: float, raw) -> list[Line]:
        lines: list[Line] = []
        for index in range(textpage.count_rects()):
            left, bottom, right, top = textpage.get_rect(index)
            text = textpage.get_text_bounded(left, bottom, right, top)
            text = " ".join(text.split())
            if not text:
                continue
            char = textpage.get_index((left + right) / 2, (top + bottom) / 2, 2, 2)
            size = (
                raw.FPDFText_GetFontSize(textpage.raw, char)
                if char is not None and char >= 0
                else 0.0
            )
            box = [left, height - top, right, height - bottom]
            previous = lines[-1] if lines else None
            if (
                previous is not None
                and abs(previous.box[1] - box[1]) < 0.5 * previous.height
                and 0 <= box[0] - previous.box[2] < 2 * previous.height
            ):
                previous.text = f"{previous.text} {text}"
                previous.box = [
                    min(previous.box[0], box[0]),
                    min(previous.box[1], box[1]),
                    max(previous.box[2], box[2]),
                    max(previous.box[3], box[3]),
                ]
                continue
            lines.append(Line(text, box, float(size)))
        return lines

    def large_pictures(self, page, width: float, height: float, raw) -> list[tuple]:
        regions = []
        page_area = max(width * height, 1.0)
        for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=2):
            left, bottom, right, top = obj.get_bounds()
            left, right = max(left, 0.0), min(right, width)
            bottom, top = max(bottom, 0.0), min(top, height)
            area = (right - left) * (top - bottom)
            if area / page_area < MIN_PICTURE_SHARE:
                continue
            pixels = tuple(obj.get_px_size())
            key = (round(left / 5), round(bottom / 5), round(right / 5), round(top / 5), pixels)
            regions.append((key, (left, height - top, right, height - bottom)))
        return regions

    def ocr_region(self, page, region: tuple[float, float, float, float]) -> list[Line]:
        left, top, right, bottom = region
        if (right - left) * OCR_SCALE < MIN_PICTURE_PIXELS or (bottom - top) * OCR_SCALE < 24:
            return []
        width, height = page.get_size()
        bitmap = page.render(
            scale=OCR_SCALE,
            crop=(left, height - bottom, width - right, top),
        )
        image = bitmap.to_pil()
        try:
            return ocr_lines(image, OCR_SCALE, (left, top))
        finally:
            image.close()
            bitmap.close()

    @staticmethod
    def merge(lines: list[Line], found: list[Line]) -> list[Line]:
        fresh = [line for line in found if not any(overlaps(line.box, old.box) for old in lines)]
        return lines + fresh

    # Office and web ------------------------------------------------------

    def pptx(self, path: Path) -> RawDocument:
        from pptx import Presentation
        from pptx.enum.shapes import MSO_SHAPE_TYPE

        try:
            presentation = Presentation(str(path))
        except Exception as error:
            raise IngestError("conversion_failed", f"Could not open slides: {error}") from error
        blocks: list[RawBlock] = []

        def walk(shapes) -> Iterator:
            for shape in shapes:
                if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                    yield from walk(shape.shapes)
                else:
                    yield shape

        for number, slide in enumerate(presentation.slides, start=1):
            title_shape = slide.shapes.title
            title = title_shape.text_frame.text.strip() if title_shape is not None else ""
            heading = f"## Slide {number}" + (f": {title}" if title else "")
            blocks.append(RawBlock(text=heading, kind="section_header"))
            ordered = sorted(walk(slide.shapes), key=lambda s: ((s.top or 0), (s.left or 0)))
            for shape in ordered:
                if shape is title_shape:
                    continue
                if shape.has_text_frame:
                    for paragraph in shape.text_frame.paragraphs:
                        text = "".join(run.text for run in paragraph.runs).strip()
                        if text:
                            kind = "list_item" if paragraph.level else "text"
                            prefix = "- " if paragraph.level else ""
                            blocks.append(RawBlock(text=prefix + text, kind=kind))
                elif getattr(shape, "has_table", False) and shape.has_table:
                    rows = [[cell.text for cell in row.cells] for row in shape.table.rows]
                    if table := markdown_table(rows):
                        blocks.append(RawBlock(text=table, kind="table"))
                elif shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                    blocks.extend(self.picture_blocks(shape.image.blob))
            if slide.has_notes_slide:
                notes = slide.notes_slide.notes_text_frame.text.strip()
                if notes:
                    blocks.append(RawBlock(text=f"Notes: {notes}", kind="text"))
        return RawDocument(parser=self.parser(), blocks=blocks)

    def picture_blocks(self, data: bytes) -> list[RawBlock]:
        from PIL import Image, UnidentifiedImageError

        try:
            with Image.open(io.BytesIO(data)) as image:
                if min(image.size) < 24 or max(image.size) < MIN_PICTURE_PIXELS:
                    return []
                rgb = image.convert("RGB")
        except (UnidentifiedImageError, OSError):
            return []
        try:
            lines = ocr_lines(rgb)
        finally:
            rgb.close()
        return blocks_from_paragraphs(group_lines(lines), None, 0.0, False)

    def image(self, path: Path) -> RawDocument:
        blocks = self.picture_blocks(path.read_bytes())
        return RawDocument(parser=self.parser(), blocks=blocks)

    def docx(self, path: Path) -> RawDocument:
        import docx
        from docx.table import Table
        from docx.text.paragraph import Paragraph as DocxParagraph

        try:
            document = docx.Document(str(path))
        except Exception as error:
            raise IngestError("conversion_failed", f"Could not open document: {error}") from error
        blocks: list[RawBlock] = []
        title = document.core_properties.title or None
        for child in document.element.body.iterchildren():
            tag = child.tag.rsplit("}", 1)[-1]
            if tag == "p":
                paragraph = DocxParagraph(child, document)
                for blip in child.iter(
                    "{http://schemas.openxmlformats.org/drawingml/2006/main}blip"
                ):
                    target = blip.get(
                        "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"
                    )
                    part = document.part.related_parts.get(target) if target else None
                    if part is not None:
                        blocks.extend(self.picture_blocks(part.blob))
                text = paragraph.text.strip()
                if not text:
                    continue
                style = (paragraph.style.name or "").lower() if paragraph.style else ""
                if style == "title":
                    blocks.append(RawBlock(text=f"# {text}", kind="title"))
                elif style.startswith("heading"):
                    digits = "".join(ch for ch in style if ch.isdigit())
                    level = min(int(digits or 1) + 1, 6)
                    blocks.append(RawBlock(text=f"{'#' * level} {text}", kind="section_header"))
                elif "list" in style:
                    blocks.append(RawBlock(text=f"- {text}", kind="list_item"))
                else:
                    blocks.append(RawBlock(text=text, kind="text"))
            elif tag == "tbl":
                table = Table(child, document)
                rows = [[cell.text for cell in row.cells] for row in table.rows]
                if text := markdown_table(rows):
                    blocks.append(RawBlock(text=text, kind="table"))
        return RawDocument(title=title, parser=self.parser(), blocks=blocks)

    def html(self, path: Path) -> RawDocument:
        from bs4 import BeautifulSoup, NavigableString, Tag

        soup = BeautifulSoup(path.read_bytes(), "html.parser")
        title = soup.title.get_text(" ", strip=True) if soup.title else None
        for tag in soup.find_all(SKIP_HTML_TAGS):
            tag.decompose()
        root = soup.body or soup
        blocks: list[RawBlock] = []
        loose: list[str] = []

        def flush() -> None:
            text = " ".join(" ".join(loose).split())
            loose.clear()
            if text:
                blocks.append(RawBlock(text=text, kind="text"))

        def visit(node) -> None:
            for child in node.children:
                if isinstance(child, NavigableString):
                    if child.strip():
                        loose.append(str(child))
                    continue
                if not isinstance(child, Tag):
                    continue
                name = child.name
                if name in ("h1", "h2", "h3", "h4", "h5", "h6"):
                    flush()
                    text = child.get_text(" ", strip=True)
                    if text:
                        level = min(int(name[1]) + 1, 6)
                        blocks.append(RawBlock(text=f"{'#' * level} {text}", kind="section_header"))
                elif name == "pre":
                    flush()
                    code = child.get_text().strip("\n")
                    if code.strip():
                        blocks.append(RawBlock(text=f"```\n{code}\n```", kind="code"))
                elif name == "li":
                    flush()
                    text = " ".join(child.get_text(" ", strip=True).split())
                    if text:
                        blocks.append(RawBlock(text=f"- {text}", kind="list_item"))
                elif name == "table":
                    flush()
                    rows = [
                        [cell.get_text(" ", strip=True) for cell in row.find_all(["td", "th"])]
                        for row in child.find_all("tr")
                    ]
                    if text := markdown_table(rows):
                        blocks.append(RawBlock(text=text, kind="table"))
                elif name in ("p", "blockquote", "dd", "dt", "figcaption", "caption"):
                    flush()
                    text = " ".join(child.get_text(" ", strip=True).split())
                    if text:
                        blocks.append(RawBlock(text=text, kind="text"))
                elif name in ("br",):
                    continue
                elif name in (
                    "div",
                    "section",
                    "article",
                    "main",
                    "ul",
                    "ol",
                    "dl",
                    "body",
                    "span",
                    "a",
                    "strong",
                    "em",
                    "b",
                    "i",
                    "code",
                    "small",
                    "label",
                    "figure",
                    "aside",
                    "details",
                    "summary",
                    "center",
                    "font",
                ):
                    if name in (
                        "div",
                        "section",
                        "article",
                        "main",
                        "ul",
                        "ol",
                        "dl",
                        "figure",
                        "aside",
                        "details",
                    ):
                        flush()
                    visit(child)
                    if name in ("div", "section", "article", "main", "figure", "aside"):
                        flush()
                else:
                    visit(child)
            return None

        visit(root)
        flush()
        return RawDocument(title=title, parser=self.parser(), blocks=blocks)

    def markdown(self, path: Path) -> RawDocument:
        text = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.DOTALL)
        blocks: list[RawBlock] = []
        current: list[str] = []
        fenced = False
        for line in text.split("\n"):
            if line.lstrip().startswith("```"):
                fenced = not fenced
                current.append(line)
                continue
            if not fenced and not line.strip():
                if current:
                    blocks.append(markdown_block("\n".join(current)))
                    current = []
                continue
            if not fenced and re.match(r"#{1,6} ", line) and current:
                blocks.append(markdown_block("\n".join(current)))
                current = []
            current.append(line.rstrip())
            if not fenced and re.match(r"#{1,6} ", line):
                blocks.append(markdown_block("\n".join(current)))
                current = []
        if current:
            blocks.append(markdown_block("\n".join(current)))
        return RawDocument(parser=self.parser(), blocks=[block for block in blocks if block.text])


def markdown_block(text: str) -> RawBlock:
    text = text.strip("\n")
    if re.match(r"#{1,6} ", text):
        return RawBlock(text=text, kind="section_header")
    if text.startswith("```"):
        return RawBlock(text=text, kind="code")
    if re.match(r"([-*+]|\d+\.) ", text):
        return RawBlock(text=text, kind="list_item")
    return RawBlock(text=text, kind="text")


def markdown_table(rows: list[list[str]]) -> str:
    rows = [[" ".join(cell.split()).replace("|", "\\|") for cell in row] for row in rows if row]
    rows = [row for row in rows if any(row)]
    if not rows:
        return ""
    width = max(len(row) for row in rows)
    rows = [row + [""] * (width - len(row)) for row in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "|" + " --- |" * width]
    lines += ["| " + " | ".join(row) + " |" for row in rows[1:]]
    return "\n".join(lines)
