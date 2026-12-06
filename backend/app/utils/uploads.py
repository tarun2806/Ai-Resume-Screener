import io
import os
import zipfile

from app.config import settings

MAX_UPLOAD_BYTES = settings.max_upload_mb * 1024 * 1024  # default 5 MB
ALLOWED_EXTENSIONS = {".pdf", ".docx"}


class UploadValidationError(ValueError):
    pass


def validate_upload(filename: str, content: bytes) -> str:
    """
    Validate an uploaded resume file.
    Returns the normalized extension. Raises UploadValidationError.
    """
    if not filename:
        raise UploadValidationError("Missing filename")

    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise UploadValidationError(
            f"Unsupported file type '{ext}'. Only .pdf and .docx are allowed."
        )

    if len(content) == 0:
        raise UploadValidationError("Uploaded file is empty")

    if len(content) > MAX_UPLOAD_BYTES:
        raise UploadValidationError("File exceeds the 5 MB size limit")

    # Magic-byte sniffing (extension alone is not trustworthy)
    head = content[:8]
    if ext == ".pdf":
        # %PDF- header may be preceded by a small binary preamble.
        if b"%PDF-" not in content[:1024]:
            raise UploadValidationError("File content does not look like a valid PDF")
    if ext == ".docx":
        if not head.startswith(b"PK\x03\x04"):
            raise UploadValidationError("File content does not look like a valid DOCX")
        # DOCX is a ZIP package; reject corrupt archives, non-document zips,
        # and decompression bombs — all checked from central-directory
        # metadata before any entry is inflated.
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                infos = zf.infolist()
                names = [i.filename for i in infos]
                if "word/document.xml" not in names:
                    raise UploadValidationError("File is not a valid DOCX document")
                if len(infos) > settings.max_zip_entries:
                    raise UploadValidationError("DOCX archive has too many entries")
                if len(set(names)) != len(names):
                    raise UploadValidationError("DOCX archive contains duplicate entries")
                nested = (".zip", ".docx", ".xlsx", ".pptx", ".jar")
                if any(n.lower().endswith(nested) for n in names):
                    raise UploadValidationError("DOCX archive contains a nested archive")
                total_uncompressed = sum(i.file_size for i in infos)
                if total_uncompressed > settings.max_zip_uncompressed_mb * 1024 * 1024:
                    raise UploadValidationError("DOCX archive expands beyond the safe size limit")
                total_compressed = sum(max(i.compress_size, 1) for i in infos)
                # Ratio guard only applies to meaningfully large payloads —
                # tiny archives legitimately compress >100x.
                if (total_uncompressed > 1024 * 1024
                        and total_uncompressed / total_compressed > settings.max_zip_ratio):
                    raise UploadValidationError("DOCX archive has an unsafe compression ratio")
        except zipfile.BadZipFile as e:
            raise UploadValidationError("File is a corrupt or invalid DOCX archive") from e

    return ext


async def read_and_validate(file) -> bytes:
    """Read an UploadFile with a hard size cap, then validate it."""
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    validate_upload(file.filename or "", content)
    return content


def ensure_uploads_enabled() -> None:
    """Reject uploads when UPLOADS_ENABLED=false (public demo mode).
    Raises fastapi.HTTPException 403."""
    from fastapi import HTTPException
    from app.config import settings

    if not settings.uploads_enabled:
        raise HTTPException(
            status_code=403,
            detail="Resume uploads are disabled on this public demo deployment",
        )
