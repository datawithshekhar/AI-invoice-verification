"""Text extraction and OCR module for digital and scanned invoices.

Responsible for:
- Accepting uploaded PDF, JPG, and PNG invoices (file paths, bytes, or Streamlit uploads).
- Extracting embedded text from digital PDFs using PyMuPDF.
- Detecting PDF pages with insufficient extractable text (scanned/image-only pages).
- Converting scanned PDF pages into images using PyMuPDF (no Poppler required).
- Running Tesseract OCR (via pytesseract) on scanned PDF pages and JPG/PNG images.
- Returning extracted text in a clean, structured dictionary.
- Handling empty, corrupt, encrypted, and unsupported files gracefully.
- Using INR (Indian Rupees, ₹) as the project default currency metadata.
"""

from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps, UnidentifiedImageError

import config

try:
    import pymupdf
except ImportError:
    pymupdf = None  # type: ignore[assignment]

try:
    import pytesseract
except ImportError:
    pytesseract = None  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _configure_tesseract() -> tuple[bool, str | None]:
    """Verify pytesseract and the Tesseract OCR binary are available on this OS."""
    if pytesseract is None:
        return (
            False,
            "The 'pytesseract' Python package is not installed. "
            "Check that 'pytesseract' is listed in requirements.txt.",
        )

    cmd = config.resolve_tesseract_cmd()
    if not cmd:
        if os.name != "nt":
            return (
                False,
                "Tesseract OCR executable was not found on this Linux/cloud environment. "
                "Ensure 'packages.txt' contains 'tesseract-ocr', push to GitHub, and "
                "reboot/redeploy the Streamlit Community Cloud app.",
            )
        return (
            False,
            "Tesseract OCR executable was not found. Install Tesseract OCR on Windows "
            "or set TESSERACT_CMD in your local .env file.",
        )

    pytesseract.pytesseract.tesseract_cmd = cmd
    return True, None


def _base_result(file_name: str, file_type: str = "unknown") -> dict[str, Any]:
    """Create a consistent structured result template."""
    return {
        "success": False,
        "file_name": file_name,
        "file_type": file_type,
        "currency": config.DEFAULT_CURRENCY,
        "currency_symbol": config.CURRENCY_SYMBOL,
        "page_count": 0,
        "extraction_method": "none",
        "full_text": "",
        "pages": [],
        "warnings": [],
        "error": None,
    }


def _read_source(source: Any, file_name: str | None = None) -> tuple[bytes, str]:
    """Normalize a Path, str, bytes, or file-like upload into (bytes, file_name)."""
    if isinstance(source, (str, Path)):
        path = Path(source)
        resolved_name = file_name or path.name
        if not path.exists():
            raise FileNotFoundError(f"File not found: {path}")
        if not path.is_file():
            raise ValueError(f"Path is not a file: {path}")
        return path.read_bytes(), resolved_name

    if isinstance(source, (bytes, bytearray)):
        return bytes(source), file_name or "uploaded_invoice"

    if hasattr(source, "getvalue"):
        data = source.getvalue()
        resolved_name = file_name or getattr(source, "name", "uploaded_invoice")
        return bytes(data), resolved_name

    if hasattr(source, "read"):
        pos = source.tell() if hasattr(source, "tell") else None
        if hasattr(source, "seek"):
            source.seek(0)
        data = source.read()
        if pos is not None and hasattr(source, "seek"):
            source.seek(pos)
        resolved_name = file_name or getattr(source, "name", "uploaded_invoice")
        return bytes(data), resolved_name

    raise TypeError(
        "Unsupported input source. Expected a file path, bytes, or Streamlit UploadedFile."
    )


def _preprocess_image_for_ocr(image: Image.Image) -> Image.Image:
    """Apply lightweight EXIF rotation, grayscale, and autocontrast for cleaner OCR."""
    image = ImageOps.exif_transpose(image)
    gray = image.convert("L")
    return ImageOps.autocontrast(gray)


def _run_ocr(image: Image.Image) -> tuple[str, str | None]:
    """Run Tesseract OCR on a Pillow image and return (text, error_or_warning)."""
    ready, err = _configure_tesseract()
    if not ready:
        return "", err

    try:
        processed = _preprocess_image_for_ocr(image)
        text = pytesseract.image_to_string(
            processed,
            lang=config.OCR_LANGUAGE,
            config="--oem 3 --psm 6",
        )
        return text.strip(), None
    except pytesseract.TesseractNotFoundError:
        if os.name != "nt":
            return (
                "",
                "Tesseract OCR could not be executed. Confirm 'tesseract-ocr' is listed "
                "in packages.txt and redeploy the Streamlit app.",
            )
        return "", "Tesseract OCR executable could not be executed. Check your local Tesseract installation or TESSERACT_CMD."
    except pytesseract.TesseractError as exc:
        return "", f"Tesseract OCR engine error (check language pack '{config.OCR_LANGUAGE}'): {exc}"
    except OSError as exc:
        return "", f"Operating system error while running Tesseract OCR: {exc}"
    except Exception as exc:
        return "", f"OCR processing failed: {exc}"


def _extract_pdf(file_bytes: bytes, result: dict[str, Any], min_chars: int, dpi: int) -> dict[str, Any]:
    """Extract text from each page of a PDF, falling back to OCR when needed."""
    if pymupdf is None:
        result["error"] = (
            "PyMuPDF ('pymupdf') is not installed. Run 'pip install pymupdf' to process PDF files."
        )
        return result

    try:
        doc = pymupdf.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        result["error"] = f"Could not open PDF file (it may be corrupted or invalid): {exc}"
        return result

    try:
        if doc.needs_pass:
            result["error"] = "This PDF is password-protected. Please upload an unlocked PDF."
            return result

        if doc.page_count == 0:
            result["error"] = "This PDF contains zero pages."
            return result

        result["page_count"] = doc.page_count
        methods_used: set[str] = set()
        page_texts: list[str] = []
        first_ocr_error: str | None = None

        for page_index in range(doc.page_count):
            page_num = page_index + 1
            page = doc.load_page(page_index)
            digital_text = (page.get_text("text") or "").strip()
            digital_non_ws = len("".join(digital_text.split()))

            if digital_non_ws >= min_chars:
                methods_used.add("digital_pdf")
                result["pages"].append(
                    {
                        "page_number": page_num,
                        "method": "digital_pdf",
                        "char_count": len(digital_text),
                        "text": digital_text,
                        "warning": None,
                    }
                )
                page_texts.append(f"--- Page {page_num} (Digital PDF) ---\n{digital_text}")
                continue

            # Insufficient embedded text -> convert page to image and apply Tesseract OCR
            warning_msg = (
                f"Page {page_num} had insufficient extractable text ({digital_non_ws} chars); "
                "applied Tesseract OCR."
            )
            result["warnings"].append(warning_msg)

            try:
                pixmap = page.get_pixmap(dpi=dpi, alpha=False)
                img = Image.open(io.BytesIO(pixmap.tobytes("png")))
            except Exception as exc:
                page_err = f"Failed to render page {page_num} as image: {exc}"
                result["warnings"].append(page_err)
                result["pages"].append(
                    {
                        "page_number": page_num,
                        "method": "ocr_pdf",
                        "char_count": len(digital_text),
                        "text": digital_text,
                        "warning": page_err,
                    }
                )
                if digital_text:
                    page_texts.append(f"--- Page {page_num} (Partial Text) ---\n{digital_text}")
                continue

            ocr_text, ocr_err = _run_ocr(img)
            page_warning = ocr_err
            if ocr_err:
                if first_ocr_error is None:
                    first_ocr_error = ocr_err
                result["warnings"].append(f"Page {page_num}: {ocr_err}")

            # Prefer OCR text when available; otherwise keep any tiny digital text snippet
            final_text = ocr_text if ocr_text else digital_text
            if not final_text and not page_warning:
                page_warning = f"Page {page_num}: No readable text detected by OCR."
                result["warnings"].append(page_warning)

            methods_used.add("ocr_pdf")
            result["pages"].append(
                {
                    "page_number": page_num,
                    "method": "ocr_pdf",
                    "char_count": len(final_text),
                    "text": final_text,
                    "warning": page_warning,
                }
            )
            if final_text:
                page_texts.append(f"--- Page {page_num} (OCR) ---\n{final_text}")

        if methods_used == {"digital_pdf"}:
            result["extraction_method"] = "digital_pdf"
        elif methods_used == {"ocr_pdf"}:
            result["extraction_method"] = "ocr_pdf"
        elif methods_used:
            result["extraction_method"] = "mixed_pdf"

        result["full_text"] = "\n\n".join(page_texts).strip()
        if not result["full_text"]:
            result["error"] = first_ocr_error or (
                "No readable text could be extracted from this PDF. "
                "Check scan quality or ensure Tesseract OCR is properly configured."
            )
            return result

        result["success"] = True
        return result
    finally:
        doc.close()


def _extract_image(file_bytes: bytes, result: dict[str, Any]) -> dict[str, Any]:
    """Run Tesseract OCR on a JPG or PNG invoice image."""
    try:
        with Image.open(io.BytesIO(file_bytes)) as img:
            img.load()
            ocr_text, ocr_err = _run_ocr(img)
    except UnidentifiedImageError:
        result["error"] = "The uploaded image file is corrupted or not a valid JPG/PNG image."
        return result
    except OSError as exc:
        result["error"] = f"Could not read the image file (it may be corrupted or truncated): {exc}"
        return result

    result["page_count"] = 1
    result["extraction_method"] = "ocr_image"

    if ocr_err:
        result["error"] = ocr_err
        result["pages"].append(
            {
                "page_number": 1,
                "method": "ocr_image",
                "char_count": 0,
                "text": "",
                "warning": ocr_err,
            }
        )
        return result

    if not ocr_text:
        msg = "No readable text was detected in the image. Try a clearer, higher-resolution scan."
        result["error"] = msg
        result["warnings"].append(msg)
        result["pages"].append(
            {
                "page_number": 1,
                "method": "ocr_image",
                "char_count": 0,
                "text": "",
                "warning": msg,
            }
        )
        return result

    result["pages"].append(
        {
            "page_number": 1,
            "method": "ocr_image",
            "char_count": len(ocr_text),
            "text": ocr_text,
            "warning": None,
        }
    )
    result["full_text"] = ocr_text
    result["success"] = True
    return result


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def render_pdf_preview_images(
    file_bytes: bytes,
    max_pages: int = 5,
    dpi: int = 140,
) -> tuple[list[Image.Image], int, str | None]:
    """Render PDF pages as Pillow images for reliable UI preview.

    Returns (images, total_page_count, error_message).
    """
    if pymupdf is None:
        return [], 0, "PyMuPDF is not installed."
    if not file_bytes:
        return [], 0, "The PDF file is empty."

    try:
        doc = pymupdf.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        return [], 0, f"Could not open PDF for preview: {exc}"

    try:
        if doc.needs_pass:
            return [], 0, "PDF is password-protected."
        total = doc.page_count
        images: list[Image.Image] = []
        for idx in range(min(total, max_pages)):
            pix = doc.load_page(idx).get_pixmap(dpi=dpi, alpha=False)
            images.append(Image.open(io.BytesIO(pix.tobytes("png"))))
        return images, total, None
    except Exception as exc:
        return [], 0, f"Failed to render PDF preview: {exc}"
    finally:
        doc.close()


def extract_document(
    source: Any,
    file_name: str | None = None,
    min_chars_per_page: int | None = None,
    dpi: int | None = None,
) -> dict[str, Any]:
    """Extract text from a PDF, JPG, or PNG invoice and return structured output.

    Parameters
    ----------
    source:
        File path (str/Path), raw bytes, or Streamlit UploadedFile.
    file_name:
        Optional original filename (used to detect type when passing raw bytes).
    min_chars_per_page:
        Minimum non-whitespace characters required to accept digital PDF text
        without falling back to OCR. Defaults to ``config.MIN_TEXT_CHARS_PER_PAGE``.
    dpi:
        Rendering resolution used when converting scanned PDF pages for OCR.
        Defaults to ``config.OCR_DPI``.
    """
    min_chars = config.MIN_TEXT_CHARS_PER_PAGE if min_chars_per_page is None else min_chars_per_page
    render_dpi = config.OCR_DPI if dpi is None else dpi

    fallback_name = file_name or getattr(source, "name", "uploaded_invoice")
    try:
        file_bytes, resolved_name = _read_source(source, file_name=file_name)
    except Exception as exc:
        res = _base_result(str(fallback_name))
        res["error"] = str(exc)
        return res

    ext = Path(resolved_name).suffix.lower()
    file_type_map = {
        ".pdf": "pdf",
        ".jpg": "jpg",
        ".jpeg": "jpg",
        ".png": "png",
    }
    file_type = file_type_map.get(ext, "unknown")
    result = _base_result(resolved_name, file_type)

    if len(file_bytes) == 0:
        result["error"] = "The uploaded file is empty (0 bytes). Please upload a valid invoice."
        return result

    if ext not in config.SUPPORTED_EXTENSIONS:
        supported = ", ".join(config.SUPPORTED_EXTENSIONS)
        result["error"] = (
            f"Unsupported file format '{ext or 'none'}'. "
            f"Please upload one of: {supported}."
        )
        return result

    if file_type == "pdf":
        return _extract_pdf(file_bytes, result, min_chars=min_chars, dpi=render_dpi)

    return _extract_image(file_bytes, result)


def extract_text(file_path: str | Path) -> str:
    """Convenience wrapper returning extracted full text string for a file path."""
    result = extract_document(file_path)
    if not result["success"]:
        raise ValueError(result["error"] or "Failed to extract text from document.")
    return result["full_text"]
