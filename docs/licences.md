# Dependency licences

Audit for PKG-01. Licences were read from the package registries (PyPI and npm) and project READMEs on 2026-12-20. Re-check before the first release. The project itself is MIT.

## Used

| Dependency | Licence | How it is used |
|---|---|---|
| Tauri 2 | MIT or Apache-2.0 | Desktop shell: window, native dialogs, sidecar launch |
| React 19 | MIT | Desktop user interface |
| pdfjs-dist | Apache-2.0 | Shows source PDFs and highlights cited quotes |
| Docling | MIT | Parses PDF, DOCX, PPTX, HTML and Markdown into text with page and box provenance; its HybridChunker splits sources |
| docling-layout-heron (model) | Apache-2.0 | Layout analysis inside Docling |
| docling-models (models) | CDLA-Permissive-2.0 and Apache-2.0 | Table and layout models inside Docling |
| EasyOCR | Apache-2.0 | Optional OCR with Polish and English models, used by Docling when OCR is on (checked in the installed package metadata on 2026-12-20) |
| python-bidi | LGPL (PyPI classifier) | Pulled in by EasyOCR; used unmodified as an imported library |
| pypdfium2 | BSD-3-Clause or Apache-2.0 (bundled PDFium is BSD-3-Clause) | PDF rendering and text extraction for Docling; the replacement for PyMuPDF |
| LanceDB | Apache-2.0 | Embedded vector, full-text and hybrid index |
| sentence-transformers | Apache-2.0 | Runs the embedding models |
| Qwen3-Embedding-0.6B (weights) | Apache-2.0 | Default embedding model |
| EmbeddingGemma 2 (weights) | Apache-2.0 | Low-end embedding option (270M text backbone) |
| FastAPI | MIT | Local sidecar API on 127.0.0.1 |
| mcp (Python SDK) | MIT | stdio MCP server `cockpit-mcp` |
| genanki | MIT | Builds `.apkg` files as the Anki export fallback |
| keyring | MIT | Stores secrets in the OS keychain |
| httpx | BSD-3-Clause | HTTP client for AnkiConnect and Google APIs |

## Excluded

| Dependency | Licence | Why excluded | Alternative |
|---|---|---|---|
| PyMuPDF | AGPL-3.0 or commercial | AGPL is not accepted | pypdfium2 through Docling |
| pymupdf-layout | Unverified | Licence could not be confirmed | Docling layout models |
| Marker | GPL code and restricted model weights | Weights limit commercial use | Docling |
| embeddinggemma-300m | Gemma licence, gated | Gated terms with use restrictions | Qwen3-Embedding-0.6B, or the EmbeddingGemma 2 Apache-2.0 weights |

No AGPL or GPL dependency is used.

## Not bundled

- AnkiConnect is an Anki add-on. The app only calls it over HTTP on 127.0.0.1:8765 and ships none of its code.
- The `claude` and `gh` command-line tools belong to the user. The app starts them as separate programs and never bundles or modifies them.
