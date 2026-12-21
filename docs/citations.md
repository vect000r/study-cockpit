# Citations

Answers use strict citations. A claim is kept only when a quote from your sources backs it.

## Marker format

Claude must end each claim sentence with one or more markers:

```
[[cite:<chunk_id>|"<exact quote>"]]
```

When the sources do not support an answer, it must reply exactly `NO_SUPPORT`.

## How the app checks

After `claude` finishes, the sidecar checks every marker:

- Quote and passage are normalised first: Unicode NFKC, whitespace, soft hyphens, line-end hyphenation, curly quotes and ligatures. Polish letters are kept as they are.
- The quote must be an exact substring of the cited passage and at least 3 words long.
- A sentence is verified when at least one of its markers passes.

## What you see

- **Chips**: each verified marker becomes a chip. Click it to open the source at the page with the quote highlighted, or the Markdown with the span highlighted.
- **Dropped**: a sentence without a passing marker is removed from the answer and listed as dropped, with the reason.
- **Refused**: when nothing is verified, or the reply is `NO_SUPPORT`, the app shows "Not found in your sources".
- Saved chats keep the answer, the quotes and a list of dropped claims.

The same check applies to generated flashcards. Cards that fail are rejected.

## Known limits

- Scanned PDFs need OCR. Tick **OCR (for scanned PDFs, slower)** when you import; OCR is set to Polish and English and is off by default.
- Highlight boxes are block-level, so a highlight covers the whole text block that holds the quote.
- A verified quote proves the words are in your source. It does not prove the claim is a correct reading of them.
