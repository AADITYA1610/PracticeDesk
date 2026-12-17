import pymupdf

from PIL import Image, ImageDraw

from processing.worker import extract_document


def create_text_pdf(path):
    """Create a PDF containing selectable text."""

    pdf = pymupdf.open()
    page = pdf.new_page()

    page.insert_text(
        (72, 100),
        "INVOICE NUMBER: INV-2026-001",
        fontsize=16,
    )

    page.insert_text(
        (72, 140),
        "Vendor: ABC Supplies",
        fontsize=14,
    )

    page.insert_text(
        (72, 180),
        "Total Amount: 1500.00",
        fontsize=14,
    )

    pdf.save(path)
    pdf.close()


def create_scanned_pdf(path, image_path):
    """Create a PDF containing an image instead of selectable text."""

    image = Image.new("RGB", (1600, 1000), "white")
    draw = ImageDraw.Draw(image)

    draw.text(
        (100, 150),
        "INVOICE NUMBER: INV-2026-002",
        fill="black",
    )

    draw.text(
        (100, 250),
        "TOTAL AMOUNT: 2500",
        fill="black",
    )

    image.save(image_path)

    pdf = pymupdf.open()
    page = pdf.new_page(width=800, height=500)

    page.insert_image(
        page.rect,
        filename=str(image_path),
    )

    pdf.save(path)
    pdf.close()


def test_extract_selectable_pdf_text(tmp_path):
    pdf_path = tmp_path / "selectable.pdf"

    create_text_pdf(pdf_path)

    pages = extract_document(pdf_path, "selectable.pdf")

    assert len(pages) == 1
    assert pages[0]["method"] == "native_text"
    assert "INV-2026-001" in pages[0]["text"]
    assert "ABC Supplies" in pages[0]["text"]
    assert len(pages[0]["blocks"]) > 0


def test_extract_scanned_pdf_using_ocr(tmp_path):
    pdf_path = tmp_path / "scanned.pdf"
    image_path = tmp_path / "invoice.png"

    create_scanned_pdf(pdf_path, image_path)

    pages = extract_document(pdf_path, "scanned.pdf")

    assert len(pages) == 1
    assert pages[0]["method"] == "ocr"
    assert "INVOICE" in pages[0]["text"].upper()
    assert "2500" in pages[0]["text"]
    assert len(pages[0]["blocks"]) > 0


import pytest


def test_corrupted_pdf_raises_error(tmp_path):
    pdf_path = tmp_path / "corrupted.pdf"
    pdf_path.write_bytes(b"This is not a valid PDF file.")

    with pytest.raises(Exception):
        extract_document(pdf_path, "corrupted.pdf")