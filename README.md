# Clause Reading Packet

Keep a clause, its reviewed plain-language explanation, and its illustrative examples separate. A changed source sends the entry back to review instead of quietly reusing yesterday's explanation. The demo is a fictional archive's paper-pattern loan rule, not a real agreement.

```sh
python clause_packet.py demo.json
python -m unittest -v
```

Python 3.10+, standard library only. The command emits UTF-8 JSON. Exit 0 means all anchors match; exit 1 means one or more entries need review; exit 2 means malformed input or an I/O error, with no JSON on stdout. Programmatic callers can use `compile_packet(payload)`.

## Prepare a packet

1. Put each synthetic source in `sources` as `{id,revision,text}`, with unique, non-personal opaque identifiers.
2. The caller reviews the original and separately supplies its explanation. Freeze the source's revision and SHA-256 of the UTF-8 bytes of `text` (not the enclosing JSON's bytes). Record the exact quote and its zero-based Unicode **codepoint** interval `[start,end)`. This is neither byte offset nor UTF-16 unit count. No normalization, trimming, newline conversion, or approximate reanchoring is done.
3. Record the entry in `reviews` with exact keys `id`, `source_id`, `expected_revision`, `expected_source_sha256`, `start`, `end`, `quote`, `explanation` and `examples`. Example objects have exact keys `id` and `text`, and up to 30 are permitted per entry. An empty list is fine.
4. Review exit 1 reports instead of treating the partial list as an approval. Supply a fresh, manually checked entry after any revision, source, or anchor mismatch. Do not update the hash merely to silence a warning.

The top-level object has `version: 1`, `sources`, and `reviews`. Both arrays require at least one element and accept at most 1,000. Each source is limited to 100,000 codepoints; each quote, explanation, and example to 10,000; the CLI input is limited to 2,000,000 bytes. Duplicate JSON keys, unexpected fields, noncanonical hash strings, invalid offsets and identifiers, blank text, escaped surrogate codepoints, and control characters other than tabs/newlines are rejected.

## How to read the output

Each accepted entry has an `original` object with the exact excerpt, source ID, revision, source SHA-256, and span. The `explanation` object is explicitly tagged `reviewed-explanation`; each example is tagged `illustrative-example`. Example text is never inserted in the original and is not a source of terms.

Rejected entries go to `issues`: `MISSING_SOURCE`, `REVISION_CHANGED`, `SOURCE_BYTES_CHANGED`, `ANCHOR_OUTSIDE_SOURCE`, or `QUOTE_CHANGED_AT_ANCHOR`. The report intentionally does not include a rejected review's text or automatically choose another clause. `SOURCE_BYTES_CHANGED` refers to UTF-8 bytes of the decoded `text` value; it may be present even if the excerpt is unchanged. A report can contain valid entries and issues, but its overall status is then `REVIEW`.

The test suite changes “Saturday” to “Sunday” outside the sample excerpt. A substring-only check still recognizes the quote; this packet requests a fresh review. That is a reproducible comparison to an elementary baseline, not a competitor benchmark.

The tool does not read real contracts or PDFs, infer clause meaning, authenticate review authorship, verify the quality of an explanation, prescribe decisions, or provide financial or legal advice. Use trusted manual review and retain the original document separately. MIT · walker512 · independent synthetic example, not a contest entry.
