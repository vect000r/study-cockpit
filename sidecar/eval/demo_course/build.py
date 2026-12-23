import shutil
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image as PdfImage,
)
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from cockpit.ingest.convert import convert
from cockpit.settings import Settings
from cockpit.vault.courses import create_course

HERE = Path(__file__).parent
SOURCES = HERE / "sources"
FONTS = HERE / "fonts"
VAULT = HERE / "vault"
COURSE = "Demo"
FIXED_INGEST_TIME = "2026-01-01T00:00:00+00:00"
PAGE_BREAK = "\\pagebreak"
SCAN_MARKER = "!scan"
FORMULA_PREFIX = "formula: "

pdfmetrics.registerFont(TTFont("Body", str(FONTS / "LiberationSans-Regular.ttf")))
pdfmetrics.registerFont(TTFont("Body-Bold", str(FONTS / "LiberationSans-Bold.ttf")))

TITLE = ParagraphStyle("title", fontName="Body-Bold", fontSize=22, leading=28, spaceAfter=14)
HEADING = ParagraphStyle("heading", fontName="Body-Bold", fontSize=15, leading=20, spaceAfter=10)
BODY = ParagraphStyle("body", fontName="Body", fontSize=11, leading=16, spaceAfter=8)
FORMULA = ParagraphStyle(
    "formula", parent=BODY, alignment=TA_CENTER, fontSize=13, leading=20, spaceBefore=6
)
LIST_ITEM = ParagraphStyle(
    "list_item", parent=BODY, leftIndent=14, firstLineIndent=-8, spaceAfter=4
)
CELL = ParagraphStyle("cell", fontName="Body", fontSize=10, leading=13)
CELL_HEAD = ParagraphStyle("cell_head", parent=CELL, fontName="Body-Bold")


def escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def split_pages(text: str) -> list[list[str]]:
    pages: list[list[str]] = [[]]
    for line in text.splitlines():
        if line.strip() == PAGE_BREAK:
            pages.append([])
        else:
            pages[-1].append(line)
    return pages


def table_flowable(rows: list[str]):
    cells = [[cell.strip() for cell in row.strip().strip("|").split("|")] for row in rows]
    data = [
        [Paragraph(escape(cell), CELL_HEAD if index == 0 else CELL) for cell in row]
        for index, row in enumerate(cells)
    ]
    table = Table(data, hAlign="LEFT", repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def scan_flowable(lines: list[str], scratch: Path):
    font = ImageFont.truetype(str(FONTS / "LiberationSans-Regular.ttf"), 34)
    width, line_height = 1400, 60
    image = Image.new("RGB", (width, line_height * (len(lines) + 2)), "white")
    draw = ImageDraw.Draw(image)
    for index, line in enumerate(lines):
        draw.text((60, line_height * (index + 1)), line, fill="black", font=font)
    path = scratch / "scan.png"
    image.save(path, optimize=False)
    return PdfImage(str(path), width=170 * mm, height=170 * mm * image.height / width)


def page_flowables(lines: list[str], scratch: Path) -> list:
    flowables: list = []
    index = 0
    while index < len(lines):
        line = lines[index].rstrip()
        if not line.strip():
            index += 1
        elif line == SCAN_MARKER:
            body = [item.strip() for item in lines[index + 1 :] if item.strip()]
            flowables.append(scan_flowable(body, scratch))
            return flowables
        elif line.startswith("# "):
            flowables.append(Paragraph(escape(line[2:]), TITLE))
            index += 1
        elif line.startswith("## "):
            flowables.append(Paragraph(escape(line[3:]), HEADING))
            index += 1
        elif line.startswith("|"):
            end = index
            while end < len(lines) and lines[end].startswith("|"):
                end += 1
            flowables.extend([table_flowable(lines[index:end]), Spacer(1, 10)])
            index = end
        elif line.startswith("- "):
            end = index
            while end < len(lines) and lines[end].startswith("- "):
                end += 1
            for item in lines[index:end]:
                flowables.append(Paragraph(escape("- " + item[2:]), LIST_ITEM))
            index = end
        elif line.startswith(FORMULA_PREFIX):
            flowables.append(Paragraph(escape(line[len(FORMULA_PREFIX) :]), FORMULA))
            index += 1
        else:
            flowables.append(Paragraph(escape(line), BODY))
            index += 1
    return flowables


def render_pdf(source: Path, target: Path, scratch: Path) -> None:
    pages = split_pages(source.read_text(encoding="utf-8"))
    story: list = []
    for number, lines in enumerate(pages):
        if number:
            story.append(PageBreak())
        story.extend(page_flowables(lines, scratch))
    document = SimpleDocTemplate(
        str(target),
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=22 * mm,
        bottomMargin=22 * mm,
        title=source.stem,
        author="Study Cockpit",
        invariant=1,
    )
    document.build(story)


def fix_ingest_time(markdown_path: Path) -> None:
    lines = markdown_path.read_text(encoding="utf-8").split("\n")
    lines = [
        f"ingested_at: {FIXED_INGEST_TIME}" if line.startswith("ingested_at: ") else line
        for line in lines
    ]
    with markdown_path.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write("\n".join(lines))


def build() -> None:
    if VAULT.exists():
        shutil.rmtree(VAULT)
    VAULT.mkdir(parents=True)
    create_course(VAULT, "Courses", COURSE)
    settings = Settings()
    with tempfile.TemporaryDirectory() as scratch_name:
        scratch = Path(scratch_name)
        for source in sorted(SOURCES.glob("*.md")):
            pdf = scratch / f"{source.stem}.pdf"
            render_pdf(source, pdf, scratch)
            result = convert(pdf, COURSE, VAULT, settings, ocr=False)
            fix_ingest_time(result.markdown_path)
            print(source.stem, result.pages, result.parser, len(result.blocks), file=sys.stderr)


if __name__ == "__main__":
    build()
