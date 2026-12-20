import json
from importlib.metadata import version
from pathlib import Path

from cockpit.ingest.models import PDF_SUFFIX, IngestError, RawBlock, RawDocument
from cockpit.settings import Settings

SKIPPED_LABELS = {"page_header", "page_footer"}


def item_markdown(item, document) -> str | None:
    from docling_core.types.doc import (
        CodeItem,
        FormulaItem,
        ListItem,
        PictureItem,
        SectionHeaderItem,
        TableItem,
        TitleItem,
    )

    if isinstance(item, PictureItem):
        return None
    if isinstance(item, TableItem):
        return item.export_to_markdown(doc=document)
    text = getattr(item, "text", "")
    if getattr(item, "label", None) in SKIPPED_LABELS or not text.strip():
        return None
    if isinstance(item, TitleItem):
        return f"# {text}"
    if isinstance(item, SectionHeaderItem):
        return f"{'#' * min(item.level + 1, 6)} {text}"
    if isinstance(item, ListItem):
        return f"{'1.' if item.enumerated else '-'} {text}"
    if isinstance(item, CodeItem):
        return f"```\n{text}\n```"
    if isinstance(item, FormulaItem):
        return f"$$\n{text}\n$$"
    return text


def item_geometry(item, document, is_pdf: bool) -> tuple[int | None, list[list[float]]]:
    if not is_pdf or not item.prov:
        return None, []
    page = item.prov[0].page_no
    height = document.pages[page].size.height
    boxes = []
    for prov in item.prov:
        if prov.page_no == page:
            top_left = prov.bbox.to_top_left_origin(height)
            boxes.append([top_left.l, top_left.t, top_left.r, top_left.b])
    return page, boxes


class DoclingConverter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def convert(self, path: Path, ocr: bool) -> RawDocument:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption

        if ocr:
            raise IngestError("OCR is not available yet")
        options = PdfPipelineOptions(do_ocr=False)
        converter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
        )
        document = converter.convert(
            path,
            max_num_pages=self.settings.ingest_max_pages,
            max_file_size=self.settings.ingest_max_file_bytes,
        ).document
        is_pdf = path.suffix.lower() == PDF_SUFFIX
        blocks = []
        for item, _ in document.iterate_items():
            markdown = item_markdown(item, document)
            if markdown is None:
                continue
            page, boxes = item_geometry(item, document, is_pdf)
            blocks.append(
                RawBlock(
                    text=markdown,
                    kind=str(getattr(item, "label", "text")),
                    page=page,
                    bboxes=boxes,
                    self_ref=item.self_ref,
                )
            )
        return RawDocument(
            title=document.name if document.name and document.name != path.stem else None,
            pages=len(document.pages) if is_pdf else None,
            parser=f"docling {version('docling')}",
            blocks=blocks,
            docling_json=json.dumps(document.export_to_dict(), ensure_ascii=False),
        )
