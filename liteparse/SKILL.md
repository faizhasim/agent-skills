---
name: liteparse
description: OCR and layout-aware text extraction for scanned PDFs using the local `lit` (LiteParse) CLI and its OCRia-nano-1 model. Use whenever a PDF or image has no text layer — photographed or scanned pages, faxes, receipts, statutory forms, medical certificates, exam certificates — whenever Tesseract OCR output is garbled, whenever tables or reading order must be recovered from image-only pages, or whenever a password-protected PDF must be parsed and the password has to be supplied. Reach for this before reporting a scanned document as unreadable.
---

# LiteParse — local OCR and layout-aware parsing

LiteParse (`lit`) is a local document parser with its own OCR, table and layout models (OCRia-nano-1). CPU only, no network at parse time, about 0.7 s per page on an M1. It turns scanned PDFs, DOCX, XLSX and images into Markdown with headings, tables and reading order — which is why it beats plain text OCR on forms where field order carries the meaning.

## Install and verify

Check PATH first: the Nix/mise setup in these dotfiles already provides `lit`, and reinstalling it only risks a second, divergent copy.

```bash
command -v lit && lit --version && lit models list
```

Done when `lit --version` prints a 2.x version and `lit models list` names `ocria-nano`. If either fails, install it once:

```bash
# Where dotfiles declare it (home-manager/mise.nix lists pypi:liteparse),
# `mise install` is the whole step — the config lives in the Nix store.
mise install && mise which lit

# Self-managed mise without that declaration:
mise use -g pypi:liteparse@2.21.4

# No mise at all: uv is the next-best pin. nixpkgs ships liteparse, but only
# for Linux (meta.platforms), so darwin always takes the wheel.
uv tool install liteparse          # shim lands in $(uv tool dir --bin), usually ~/.local/bin

lit models pull ocria-nano         # ~75 MB: OCRia models + ONNX Runtime, one-time
```

`lit models pull` re-downloads every time it runs, so guard it with `lit models list` in scripts. Models and runtime cache in `~/.cache/liteparse/models`; point `LITEPARSE_MODEL_DIR` elsewhere to move them.

## Parse a scan

```bash
lit parse scan.pdf --format markdown --ocr-backend ocria-nano --num-workers 4
```

Stdout is the Markdown. That one command covers the usual case; add flags only for the branches below.

Done when the output carries the document's identifying fields in a readable order — issuer, dates, amounts, names — and every figure you intend to quote appears exactly once. Read the text; a non-empty exit is not the bar.

## Branches

**Locked PDF.** LiteParse needs the password; it never derives one, and exits 1 with `Error: PDF error: password required` when it is missing. Validate a candidate with a library first (`qpdf --check --password=…`, pdfjs, pypdf) so a wrong password does not masquerade as a broken file, then:

```bash
lit parse locked.pdf --password '<password>' --format markdown
```

**Password unknown.** Recover it, then pass it: Malaysian bank, insurer, EPF and telco statements use predictable patterns (DOB+IC, account last4). `qpdf --password='' --decrypt` fails on real passwords — an empty result means the file is genuinely locked, not owner-only.

**Repetition storm.** Security printing — guilloche patterns, microtext watermark bands on certificates and exam slips — can make the model emit the same background band hundreds of times as one unbroken run, burying the real content. Check before trusting output: if more than ~15% of characters sit inside whitespace-free tokens longer than 30 characters, the page is a storm; fall back to `ocrmypdf`/Tesseract, which are conservative there.

**Born-digital PDF.** Use `pdftotext -layout` instead. It keeps every line (vendor footers, page numbers) that a layout model may drop or reflow, and it is far cheaper.

**Batch.** `--continue-on-page-error` keeps one bad page from voiding the file; `-o out.md` writes the result and leaves progress lines on stderr; `--max-pages`, `--dpi` (250 with ocria-nano, else 150) and `--image-mode` cover the rest. Check the exit code, not just the file size.

## Scale and cost

Roughly 0.7 s per page and 130–750 MB RSS per document, so a 40-page scan is tens of seconds, not minutes. Model load is per process: parse many files with `lit batch-parse` rather than one `lit parse` per file when throughput matters.

## Related tools

- `pdftotext -layout` — born-digital PDFs; complete and cheap.
- `ocrmypdf` — rewrites a scan as searchable PDF/A-3b; use when the archived artifact itself must carry a text layer.
- `tesseract` / `pytesseract` — conservative fallback; worse on forms, sane on dense type.
- `qpdf` — decrypt, split, merge, linearize.
- Merging, splitting, rotating, watermarking, creating or form-filling PDFs: that is the `pdf` skill, not this one.
