
import os
from pathlib import Path

UPLOAD_ROOT = Path(
    os.getenv("UPLOAD_DIR", "uploads")
).resolve()

MAX_FILE_SIZE = 25 * 1024 * 1024

ALLOWED_FILES = {
    ".pdf": {
        "mime_type": "application/pdf",
        "signature": b"%PDF-",
    },
    ".png": {
        "mime_type": "image/png",
        "signature": b"\x89PNG\r\n\x1a\n",
    },
    ".jpg": {
        "mime_type": "image/jpeg",
        "signature": b"\xff\xd8\xff",
    },
    ".jpeg": {
        "mime_type": "image/jpeg",
        "signature": b"\xff\xd8\xff",
    },
}


def validate_file(filename: str, content: bytes):
    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_FILES:
        raise ValueError(
            "Only PDF, PNG, JPG and JPEG files are supported"
        )

    if not content:
        raise ValueError("The uploaded file is empty")

    if len(content) > MAX_FILE_SIZE:
        raise ValueError("File exceeds the 25 MB upload limit")

    expected_signature = ALLOWED_FILES[extension]["signature"]

    if not content.startswith(expected_signature):
        raise ValueError(
            "File content does not match its extension"
        )

    return ALLOWED_FILES[extension]["mime_type"]


def save_file(
    firm_id: int,
    client_id: int,
    sha256: str,
    extension: str,
    content: bytes,
):
    directory = UPLOAD_ROOT / f"firm_{firm_id}" / f"client_{client_id}"
    directory.mkdir(parents=True, exist_ok=True)

    destination = directory / f"{sha256}{extension}"

    if not destination.exists():
        temporary = destination.with_suffix(
            destination.suffix + ".tmp"
        )

        temporary.write_bytes(content)
        temporary.replace(destination)

    return destination
