---
name: liteparse
description: Use for OCR and layout-aware extraction from scanned or image-only PDFs and images (photographs, faxes, receipts, statutory forms, certificates) with the local `lit` (LiteParse) CLI and OCRia-nano-1. Trigger when a PDF has no text layer, `pdftotext` returns nothing or garbage, Tesseract output is garbled, tables or reading order must be recovered from image-only pages, or a password-protected PDF must be parsed. Do not use for born-digital PDFs where `pdftotext -layout` is complete.
---

# LiteParse — local OCR and layout-aware parsing

LiteParse is a local document parser with its own OCR, table and layout models (OCRia-nano-1). CPU only, no network at parse time, about 0.3 s per A4 page at 200 dpi on an M1. PDFs and images parse natively; DOCX, XLSX and PPTX go through LibreOffice, and fail with `Error: conversion error: LibreOffice is not installed` when it is absent. Output is Markdown with headings, tables and reading order — which is why it beats plain text OCR on forms where field order carries the meaning.

## Install and verify

Check PATH first: these dotfiles declare `pypi:liteparse`, and installing again only risks a second, divergent copy.

```bash
command -v lit && lit --version && lit models list
```

A mise shim can exist while the tool is inactive: a shim under `~/.local/share/mise/shims/` resolves, but running it prints `No version is set for shim: lit`. `lit --version` is the test that matters, not `command -v`.

Done when `lit --version` prints a 2.x version and `lit models list` names `ocria-nano@1.0.0` (or bare `ocria-nano`). Otherwise install it once, in this order:

```bash
# Dotfiles path. The declaration is pypi:liteparse at 2.21.4 in
# home-manager/mise.nix. Apply the config first if it changed, from the
# dotfiles checkout (the path below is the standard one):
cd ~/dev/github/faizhasim/dotfiles && nh home switch .
mise install
mise which lit

# Self-managed mise without that declaration:
mise use -g pypi:liteparse@2.21.4

# No mise at all: uv is the fallback pin. nixpkgs ships liteparse, but only
# for Linux (meta.platforms), so darwin always takes the PyPI wheel.
uv tool install liteparse==2.21.4   # shim lands in $(uv tool dir --bin), usually ~/.local/bin

lit models pull ocria-nano          # ~75 MB: OCRia model + ONNX Runtime, one-time
```

`uv tool dir --bin` is where uv puts the shim, so check that directory is on PATH before concluding the install failed. Guard `lit models pull` with `lit models list` in scripts — pulling re-downloads every time. Models cache in `~/.cache/liteparse/models`; point `LITEPARSE_MODEL_DIR` at an existing directory to move them.

There is no update signal: `lit models list` only reports what is installed, and `lit models pull` re-downloads whether or not the copy is stale. Two things follow. First, when nothing is installed `lit models list` prints `… (try `lit models pull ocria-nano`)`, so a substring guard on `ocria-nano` reads "absent" as "present" — match the listing shape (`ocria-nano@1.0.0`) instead. Second, models are versioned independently of `lit`, and a model-only refresh needs a manual `lit models pull ocria-nano`. The dotfiles target reconciles automatically by stamping the `lit --version` the models were last pulled for, so a liteparse upgrade or an empty model dir triggers a pull and nothing else does.

## Parse a scan

```bash
lit parse scan.pdf --format markdown --ocr-backend ocria-nano --num-workers 4
```

Stdout is the Markdown. That one command covers the usual case; add flags only for the branches below.

Done when the output carries the document's identifying fields in a readable order — issuer, dates, amounts, names — and every figure you intend to quote appears exactly once. Read the text; a non-empty exit is not the bar.

Markdown mode also deletes repeated page bands — see **Multi-page statement** before trusting a multi-page result.

## Branches and failure modes

**Multi-page statement.** Markdown output strips lines that repeat at the same position on consecutive pages, treating them as running headers and footers. On documents whose pages share a layout — statements, invoices, letters, forms — that is body text: a two-page scan here came back as 10 bytes of whitespace, another lost its issuer, date and closing balance, both with exit 0. Keep the bands whenever a source has more than one page and repeated rows:

```bash
lit parse statement.pdf --format markdown --ocr-backend ocria-nano --keep-headers-footers
```

Leave the flag off only when footers and page numbers are noise you want gone. Exit status does not reveal the loss: cross-check `--format text` (page-delimited, never stripped) or `--format json` and compare the page count plus one known figure. `lit batch-parse` renders the same way but has no such flag — passing `--keep-headers-footers` to it is a usage error (exit 2) — so it always strips.

**Office formats.** `lit parse report.docx` shells out to LibreOffice and fails with `Error: conversion error: LibreOffice is not installed.` when it is missing (macOS: `brew install --cask libreoffice`). PDFs and images need nothing beyond the model.

**Locked PDF.** LiteParse needs the password; it never derives one, and exits 1 with `Error: PDF error: password required` when it is missing. Validate a candidate with a library first (`qpdf --check --password=…`, pdfjs, pypdf) so a wrong password does not masquerade as a broken file, then:

```bash
lit parse locked.pdf --password '<password>' --format markdown
```

**Password unknown.** Recover it, then pass it: Malaysian bank, insurer, EPF and telco statements use predictable patterns (DOB+IC, account last4). `qpdf --password='' --decrypt` fails on real passwords — an empty result means the file is genuinely locked, not owner-only.

**Repetition storm.** Security printing — guilloche patterns, microtext watermark bands on certificates and exam slips — can make the model emit the same background band hundreds of times as one unbroken run, burying the real content. Check before trusting output: if more than ~15% of characters sit inside whitespace-free tokens longer than 30 characters, the page is a storm; fall back to `ocrmypdf`/Tesseract, which are conservative there.

**Born-digital PDF.** Use `pdftotext -layout` instead. It keeps every line (vendor footers, page numbers) that a layout model may drop or reflow, and it is far cheaper.

**Long or damaged file.** On `lit parse`: `-o out.md` writes the result and leaves progress on stderr; `--max-pages`, `--dpi` (250 with ocria-nano, else 150) and `--image-mode` (`off`, `placeholder`, `embed`) bound the work — though `--image-mode` only reaches inline raster art, so on a full-page scan all three values give identical output; `--extract-images` is what surfaces bytes. `--continue-on-page-error` keeps a page-level extraction error from voiding the run, but flags it only in JSON output — with `--format markdown` the page is simply absent and the exit status can still be 0, so compare page count against the source instead of trusting either.

**Many files.** `lit batch-parse <INPUT_DIR> <OUTPUT_DIR>` — two positional directories, so there is no `-o` and no `--continue-on-page-error`. `--recursive` and `--extension pdf` choose the set; `--format` defaults to `text`, so pass `--format markdown`. Batch also takes `--max-pages`, `--dpi`, `--password`, `--ocr-backend` and `--num-workers`. It writes one output per input, named after the input, keeps going past a file that fails to open, and ends with `batch complete: N succeeded, M failed`; it exits 1 when M is non-zero, so check that line rather than assuming a full run. Batch cannot keep page bands, so when a set of statements needs its repeated header and footer rows, loop `lit parse --keep-headers-footers` per file instead.

## Scale and cost

Measured on an M1 at 200 dpi: 0.56 s wall for two A4 pages, 503 MB peak RSS, model load included. Budget 0.3–0.7 s per page and up to ~750 MB, so a 40-page scan is tens of seconds, not minutes.

## Related tools

- `pdftotext -layout` — born-digital PDFs; complete and cheap.
- `ocrmypdf` — rewrites a scan as searchable PDF/A-3b; use when the archived artifact itself must carry a text layer.
- `tesseract` / `pytesseract` — conservative fallback; worse on forms, sane on dense type.
- `qpdf` — decrypt, split, merge, linearize.
- Merging, splitting, rotating, watermarking, creating or form-filling PDFs: that is the `pdf` skill, not this one.
