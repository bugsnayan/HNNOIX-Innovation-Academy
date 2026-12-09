"""
Document upload validation and storage adapter (e.g. College ID card).
Validates file extension, size (<= 5 MB), and magic header bytes.
"""

import os
import uuid
from werkzeug.utils import secure_filename

from config import Config

ALLOWED_EXTENSIONS = {"pdf", "jpg", "jpeg", "png"}
MIME_TYPES = {
    "pdf": "application/pdf",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
}


def _valid_magic_bytes(ext: str, header: bytes) -> bool:
    if ext == "pdf":
        return header.startswith(b"%PDF")
    if ext in ("jpg", "jpeg"):
        return header.startswith(b"\xff\xd8\xff")
    if ext == "png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    return False


def validate_and_save_document(file_storage, *, registration_id: str, doc_type: str = "college_id_card"):
    """
    Validate and save an uploaded document.
    Returns (metadata_dict, error_message). If no file uploaded, returns (None, None).
    """
    if not file_storage or not getattr(file_storage, "filename", ""):
        return None, None

    original_name = secure_filename(file_storage.filename)
    if "." not in original_name:
        return None, "Uploaded file must have a valid extension (.pdf, .jpg, .png)."

    ext = original_name.rsplit(".", 1)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        return None, "Allowed file types: PDF, JPG, PNG."

    data = file_storage.read()
    size = len(data)
    if size == 0:
        return None, "Uploaded file is empty."
    if size > Config.MAX_UPLOAD_BYTES:
        return None, "File size must not exceed 5 MB."

    if not _valid_magic_bytes(ext, data[:16]):
        return None, "File contents do not match the declared file type."

    os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
    stored_name = f"{registration_id}_{doc_type}_{uuid.uuid4().hex[:12]}.{ext}"
    stored_path = os.path.join(Config.UPLOAD_FOLDER, stored_name)
    with open(stored_path, "wb") as f:
        f.write(data)

    return {
        "doc_type": doc_type,
        "original_filename": original_name,
        "stored_path": stored_path,
        "mime_type": MIME_TYPES[ext],
        "size_bytes": size,
    }, None
