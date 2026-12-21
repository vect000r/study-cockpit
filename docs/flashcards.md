# Flashcards

Cards are plain Markdown files in your vault, so they work with the Obsidian Spaced Repetition plugin and survive without the app.

## Where they live

`Courses/<course>/Flashcards/*.md`. A card looks like this:

```
#flashcards/<deck>

What does the verifier require of a quote?::An exact match in the cited passage, at least 3 words.
Source: [[Sources/<slug>#page=4|<title> p. 4]] "exact quote from the source"
^sc-1a2b3c4d
```

- `::` separates front and back. A line ending in `?` or `??` marks a multi-line card.
- The `Source:` line links to the page and repeats the quote.
- The `^sc-xxxxxxxx` id keeps a card stable when you edit it. Review schedules written by the plugin (`<!--SR:...-->`) are kept untouched.

## Making cards

- On **Chat**, use **Make cards** on an answer, or use **Make cards** in the source viewer.
- The app asks `claude` for proposals and checks every quote with the same verifier as chat answers. Cards whose quote does not match are rejected.
- You review the proposals on **Cards** and accept the ones you want. One request creates at most 30 cards, and each run counts against your own Claude plan limit.

## Anki

- Open Anki with the AnkiConnect add-on (code `2055492159`) and use **Sync to Anki** on **Cards**. Decks are named `Study Cockpit::<course>::<deck>`.
- The Anki column shows the last sync per course.
- Without Anki, **Export .apkg** writes an `.apkg` file you can import yourself. The path must be an absolute `.apkg` path outside your vault.
