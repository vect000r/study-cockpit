# Dependency licences

Audit for PKG-01. Licences were read from the package registries (PyPI and npm) and project READMEs on 2026-12-20. Re-check before the first release. The project itself is MIT.

## Used

| Dependency | Licence | How it is used |
|---|---|---|
| Tauri 2 | MIT or Apache-2.0 | Desktop shell: window, native dialogs, sidecar launch |
| React 19 | MIT | Desktop user interface |
| pdfjs-dist | Apache-2.0 | Shows source PDFs and highlights cited quotes |
| pypdfium2 | BSD-3-Clause or Apache-2.0 (bundled PDFium is BSD-3-Clause) | Reads PDF text with page and box positions and renders pictures for OCR; the replacement for PyMuPDF |
| python-pptx, python-docx | MIT | Read slides, speaker notes, Word documents and their pictures |
| Beautiful Soup | MIT | Reads HTML pages |
| RapidOCR | Apache-2.0 | OCR for scans, images and pictures inside slides, PDFs and Word files, on ONNX Runtime |
| PP-OCR models (bundled with RapidOCR) | Apache-2.0 | Text detection and multilingual recognition, including Polish |
| LanceDB | Apache-2.0 | Embedded vector, full-text and hybrid index |
| sentence-transformers | Apache-2.0 | Runs the embedding models |
| EmbeddingGemma 2 (weights) | Apache-2.0 | Default embedding model, 4-bit ONNX build (270M text backbone) |
| Qwen3-Embedding-0.6B (weights) | Apache-2.0 | Optional larger embedding model |
| FastAPI | MIT | Local sidecar API on 127.0.0.1 |
| mcp (Python SDK) | MIT | stdio MCP server `cockpit-mcp` |
| genanki | MIT | Builds `.apkg` files as the Anki export fallback |
| keyring | MIT | Stores secrets in the OS keychain |
| httpx | BSD-3-Clause | HTTP client for AnkiConnect and Google APIs |

## Excluded

| Dependency | Licence | Why excluded | Alternative |
|---|---|---|---|
| PyMuPDF | AGPL-3.0 or commercial | AGPL is not accepted | pypdfium2 |
| pymupdf-layout | Unverified | Licence could not be confirmed | pypdfium2 and RapidOCR |
| Marker | GPL code and restricted model weights | Weights limit commercial use | pypdfium2 and RapidOCR |
| embeddinggemma-300m | Gemma licence, gated | Gated terms with use restrictions | Qwen3-Embedding-0.6B, or the EmbeddingGemma 2 Apache-2.0 weights |

No AGPL or GPL dependency is used.

## Not bundled

- AnkiConnect is an Anki add-on. The app only calls it over HTTP on 127.0.0.1:8765 and ships none of its code.
- The `claude` and `gh` command-line tools belong to the user. The app starts them as separate programs and never bundles or modifies them.
