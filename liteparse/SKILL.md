---
name: liteparse
description: Use this skill when a PDF (or docx/xlsx/image) is a scan and needs OCR or layout-aware extraction into Markdown, when a PDF is password-protected and needs a password passed to a parser, or when reconstructing tables and reading order from image-only pages. Covers LiteParse's `lit` CLI with the OCRia-nano-1 OCR/table model, including its install, model pull, and failure modes.
---

# LiteParse — local OCR and layout-aware parsing

LiteParse (`lit`) is a local document parser with its own small OCR + table/layout model, OCRia-nano-1. CPU only, no cloud calls, no GPU: roughly 0.7 s per page on an M1. It turns scanned PDFs, DOCX, XLSX and images into Markdown with headings, pipe/HTML tables, and reading order.

Reach for it when a PDF has **no text layer** (`pdftotext` returns nothing) or when OCR quality from Tesseract is visibly poor on printed forms and stamps. Do not use it for born-digital PDFs — `pdftotext -layout` keeps every line; the layout model may reflow or drop footers.

## Install

```bash
# nixpkgs ships liteparse for Linux only, so macOS takes the PyPI wheel via uv
uv tool install liteparse          # puts `lit` in ~/.local/bin (uv tool dir --bin)
lit models pull ocria-nano         # ~75 MB: OCRia models + ONNX Runtime, one-time
lit models list                    # shows ocria-nano@<version> and its path
```

Model and runtime land in `~/.cache/liteparse/models`; override with `LITEPARSE_MODEL_DIR`. `lit models pull` always re-downloads, so check `lit models list` first in scripts.

## Parse

```bash
# Scanned PDF -> Markdown (the usual case)
lit parse scan.pdf --format markdown --ocr-backend ocria-nano --num-workers 4

# Encrypted PDF: lit never guesses passwords
lit parse locked.pdf --password '<password>' --format markdown

# Bundled Tesseract engine instead of OCRia
lit parse scan.pdf --ocr-backend tesseract

# Born-digital PDF: text layer only, no OCR
lit parse digital.pdf --no-ocr

# Keep page-level failures from aborting a batch
lit parse big-scan.pdf --continue-on-page-error -o out.md

# Also useful: is this file hard enough to need OCR?
lit is-complex scan.pdf
```

`-o <file>` writes the result and leaves only progress lines on stderr; without it the Markdown goes to stdout. `--extract-images --image-output-dir <dir>` writes embedded images instead of `![](img_pN_M.png)` placeholders. `--max-pages`, `--dpi` (default 250 with ocria-nano, else 150), `--ocr-language`, and `--keep-headers-footers` cover the rest.

PDFs, DOCX, XLSX, PPTX and images are all accepted input.

## Failure modes worth knowing

- **Password required**: `lit` exits 1 with `Error: PDF error: password required`. Wrong passwords and unreadable pages exit 1 the same way — always check the exit code, and validate passwords first with a library (`qpdf --check`, pdfjs, pypdf) so you pass only a password that really opens the file.
- **Repetition storm**: security printing (guilloche patterns, microtext watermark bands on certificates, share certificates, exam slips) can make the model emit the watermark hundreds of times as one unbroken run, burying the real content. Treat output dominated by 30+ character whitespace-free tokens as garbage and fall back to `ocrmypdf`/Tesseract, which are more conservative there.
- **No decryption**: LiteParse reads a password you give it; it never derives one, and it cannot repair a broken xref stream. Decrypt with `qpdf --password=... --decrypt` first if the file is damaged.
- **Table fidelity**: tables come out as pipe or HTML tables. Wide financial statements are usually readable but keep column headers merged — verify amounts against the source page before trusting a reconciliation.

## Related tools

- `pdftotext -layout` (poppler) — best for born-digital PDFs; complete, cheap, no hallucinated structure.
- `ocrmypdf` — rewrites a scan as a searchable PDF/A-3b; use when the archived artifact itself must carry a text layer.
- `tesseract` / `pytesseract` — conservative fallback; worse on forms, still sane on dense type.
- `qpdf` — decrypt, linearize, split, merge; run it before `lit` on locked files when you want a reusable plaintext copy.
