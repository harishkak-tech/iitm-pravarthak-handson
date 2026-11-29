"""Rebuild scanned PDF pages with Docling and Tesseract, retaining original page numbers.

Install docling[tesserocr] and PyMuPDF. Supply a tessdata directory containing
eng.traineddata and hin.traineddata.
"""

from __future__ import annotations

import argparse
from base64 import b64decode
from itertools import batched
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

import pymupdf


IMAGE_SOURCE = re.compile(r'(src=["\'])data:image/(png|jpeg|webp);base64,([^"\']+)')
CSS = """
body { font-family: sans-serif; font-size: 10pt; line-height: 1.2 }
h1 { font-size: 18pt } h2 { font-size: 14pt } h3, h4, h5, h6 { font-size: 12pt }
p, li { margin: 0 0 5pt }
figure { margin: 6pt 0 }
img { max-width: 100% }
table { border-collapse: collapse; margin: 6pt 0; width: 100% }
td, th { border: 1px solid #888; padding: 3pt; text-align: left }
"""


def needs_ocr(page: pymupdf.Page) -> bool:
    """Find scans with an empty or incidental native text layer."""
    words = re.findall(r"[^\W\d_]+", page.get_text())
    if sum(map(len, words)) >= 60:
        return False
    return any(
        (page.rect & pymupdf.Rect(image["bbox"])).get_area() >= page.rect.get_area() * 0.15
        for image in page.get_image_info()
    )


def make_converter(tessdata: Path, threads: int):
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import OcrMode, PdfPipelineOptions, TesseractOcrOptions
    from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    options = PdfPipelineOptions(
        ocr_options=TesseractOcrOptions(
            lang=["eng", "hin"], path=str(tessdata), mode=OcrMode.FULL_PAGE, psm=3,
        ),
        accelerator_options=AcceleratorOptions(device=AcceleratorDevice.CPU, num_threads=threads),
        do_ocr=True,
        do_table_structure=True,
        generate_page_images=True,
        generate_picture_images=True,
        images_scale=2,
    )
    return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)})


def render_page(output, source_page, document, page_number):
    from docling_core.types.doc import ContentLayer, ImageRefMode

    markup = document.export_to_html(
        page_no=page_number, image_mode=ImageRefMode.EMBEDDED,
        included_content_layers={ContentLayer.BODY, ContentLayer.FURNITURE},
    )
    body = re.search(r"<body\b[^>]*>(.*?)</body>", markup, re.DOTALL | re.IGNORECASE)
    archive = pymupdf.Archive()
    image_count = 0

    def archive_image(match):
        nonlocal image_count
        image_count += 1
        name = f"figure-{image_count}.{match[2]}"
        archive.add(b64decode(match[3]), name)
        return f"{match[1]}{name}"

    html = IMAGE_SOURCE.sub(archive_image, body[1] if body else markup)
    page = output.new_page(width=source_page.rect.width, height=source_page.rect.height)
    bounds = pymupdf.Rect(32, 32, page.rect.width - 32, page.rect.height - 32)
    spare_height, scale = page.insert_htmlbox(bounds, html, css=CSS, archive=archive)
    extracted = page.get_text().strip()
    if spare_height < 0 or not extracted:
        output.delete_page(page.number)
        output.insert_pdf(source_page.parent, from_page=source_page.number, to_page=source_page.number)
        return "retained original for review (OCR produced no usable text or render failed)"

    issues = []
    if scale < 0.72:
        issues.append(f"small text (scale {scale:.2f})")
    if len(extracted) < 80:
        issues.append(f"only {len(extracted)} extracted characters")
    if "\ufffd" in extracted:
        issues.append("unmapped glyphs in extracted text")
    return "; ".join(issues)


def rebuild(path, target, converter, batch_size, only_pages, forced):
    from docling.datamodel.base_models import ConversionStatus

    with pymupdf.open(path) as source, pymupdf.open() as output, TemporaryDirectory() as work:
        if only_pages and max(only_pages) > len(source):
            raise ValueError(f"{path.name} has only {len(source)} pages")
        selected = [n for n in range(len(source)) if not only_pages or n + 1 in only_pages]
        scanned = [n for n in selected if forced or needs_ocr(source[n])]
        if not scanned and not only_pages:
            shutil.copyfile(path, target)
            print(f"{path.name}: copied {len(source)} pages", flush=True)
            return 0, 0, 0

        print(f"{path.name}: processing {len(scanned)} of {len(selected)} pages", flush=True)
        pending = iter(selected)
        current = next(pending, None)
        review = 0
        retained = 0
        batch_path = Path(work) / "pages.pdf"
        for batch in batched(scanned, batch_size):
            with pymupdf.open() as scans:
                for index in batch:
                    scans.insert_pdf(source, from_page=index, to_page=index)
                scans.save(batch_path)
            result = converter.convert(batch_path, raises_on_error=False)
            if result.status != ConversionStatus.SUCCESS:
                raise RuntimeError(f"{path.name}, pages {[i + 1 for i in batch]}: {result.status}, {result.errors}")
            for number, index in enumerate(batch, start=1):
                while current != index:
                    output.insert_pdf(source, from_page=current, to_page=current)
                    current = next(pending, None)
                issue = render_page(output, source[index], result.document, number)
                if issue:
                    review += 1
                    retained += issue.startswith("retained original")
                    print(f"  review page {index + 1}: {issue}", flush=True)
                current = next(pending, None)
            print(f"  finished through source page {batch[-1] + 1}", flush=True)
        while current is not None:
            output.insert_pdf(source, from_page=current, to_page=current)
            current = next(pending, None)
        temporary = target.with_suffix(".tmp")
        output.save(temporary, garbage=4, deflate=True)
        temporary.replace(target)
        return len(scanned), review, retained


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="PDF file or directory of PDFs")
    parser.add_argument("output", type=Path, help="Directory for converted copies")
    parser.add_argument("--tessdata", type=Path, required=True)
    parser.add_argument("--pages", nargs="+", type=int, help="Export selected 1-based pages from one PDF")
    parser.add_argument("--force-ocr", action="store_true", help="Rebuild all selected pages")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    if args.source.is_dir() and args.pages:
        parser.error("--pages requires a single PDF")
    if min([args.batch_size, args.threads, *(args.pages or [])]) < 1:
        parser.error("batch size, threads and page numbers must be positive")
    if args.output.resolve() == (args.source if args.source.is_dir() else args.source.parent).resolve():
        parser.error("choose a separate output directory to preserve the source PDFs")
    for lang in ("eng", "hin"):
        if not (args.tessdata / f"{lang}.traineddata").is_file():
            parser.error(f"missing {lang}.traineddata in {args.tessdata}")
    paths = sorted(args.source.glob("*.pdf")) if args.source.is_dir() else [args.source]
    if not paths or any(not path.is_file() for path in paths):
        parser.error("provide an existing PDF or a directory containing PDFs")
    args.output.mkdir(parents=True, exist_ok=True)
    converter = make_converter(args.tessdata.resolve(), args.threads)
    rebuilt = review = retained = failed = 0
    for path in paths:
        try:
            rebuilt_count, review_count, retained_count = rebuild(
                path, args.output / path.name, converter, args.batch_size, args.pages, args.force_ocr,
            )
        except (RuntimeError, ValueError, OSError) as exc:
            failed += 1
            print(f"FAILED {path.name}: {exc}", flush=True)
            continue
        rebuilt += rebuilt_count - retained_count
        review += review_count
        retained += retained_count
    print(f"Rebuilt {rebuilt} pages. Review {review} pages ({retained} retained originals). Failed PDFs: {failed}.")
    return int(bool(failed or retained))


if __name__ == "__main__":
    raise SystemExit(main())
