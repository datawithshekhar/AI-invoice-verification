"""Central application configuration for the AI Invoice Verification System.

Loads environment variables (via python-dotenv) and defines paths,
OCR settings, INR currency defaults, and validation tolerances used across
all modules.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

UPLOADS_DIR = BASE_DIR / "uploads"
SAMPLE_INVOICES_DIR = BASE_DIR / "sample_invoices"
DOCUMENTATION_DIR = BASE_DIR / "documentation"
DATABASE_PATH = BASE_DIR / os.getenv("DATABASE_PATH", "invoices.db")

# Default currency for all invoice extractions, totals, and validations
DEFAULT_CURRENCY = os.getenv("DEFAULT_CURRENCY", "INR")
CURRENCY_SYMBOL = "₹"

# Supported invoice document formats
SUPPORTED_EXTENSIONS = (".pdf", ".jpg", ".jpeg", ".png")

# OCR & PDF extraction settings
MIN_TEXT_CHARS_PER_PAGE = int(os.getenv("MIN_TEXT_CHARS_PER_PAGE", "30"))
OCR_DPI = int(os.getenv("OCR_DPI", "250"))
OCR_LANGUAGE = os.getenv("OCR_LANGUAGE", "eng")

# Mathematical validation tolerance (INR)
MATH_TOLERANCE = float(os.getenv("MATH_TOLERANCE", "0.01"))

# Google Gemini API configuration
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"


def get_gemini_api_key() -> str | None:
    """Return GEMINI_API_KEY from environment variables without logging it."""
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key or key.lower() == "your_gemini_api_key_here":
        return None
    return key


def is_gemini_configured() -> bool:
    """Return True if a non-placeholder GEMINI_API_KEY is available."""
    return get_gemini_api_key() is not None


def resolve_tesseract_cmd() -> str | None:
    """Locate the Tesseract OCR executable across Linux/Streamlit Cloud and Windows.

    Lookup order:
    1. ``TESSERACT_CMD`` environment variable (only if the file actually exists here).
    2. System ``PATH`` via ``shutil.which("tesseract")`` (e.g. ``/usr/bin/tesseract``).
    3. Standard Linux paths (``/usr/bin/tesseract``, ``/usr/local/bin/tesseract``).
    4. Standard Windows install paths (only when running on Windows).
    """
    env_cmd = os.getenv("TESSERACT_CMD", "").strip()
    if env_cmd and Path(env_cmd).is_file():
        return env_cmd

    which_cmd = shutil.which("tesseract")
    if which_cmd:
        return which_cmd

    if os.name != "nt":
        for linux_path in (Path("/usr/bin/tesseract"), Path("/usr/local/bin/tesseract")):
            if linux_path.is_file():
                return str(linux_path)
        return None

    local_app_data = os.getenv("LOCALAPPDATA", "")
    common_windows_paths = [
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    ]
    if local_app_data:
        common_windows_paths.append(Path(local_app_data) / "Programs" / "Tesseract-OCR" / "tesseract.exe")
    else:
        common_windows_paths.append(
            Path.home() / "AppData" / "Local" / "Programs" / "Tesseract-OCR" / "tesseract.exe"
        )

    for candidate in common_windows_paths:
        if candidate.is_file():
            return str(candidate)

    return None


def is_tesseract_available() -> bool:
    """Return True if a usable Tesseract executable is found on this system."""
    return resolve_tesseract_cmd() is not None


TESSERACT_CMD = resolve_tesseract_cmd()
