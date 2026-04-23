"""
MediCare - Supabase Storage Helper
===================================
Handles all file uploads/downloads via Supabase Storage.
No Django media folder is used — all files go to Supabase buckets.

Buckets:
  - "reports"     → patient medical reports
  - "doctor-docs" → doctor photo, certificate, NOC
"""

import os
import uuid
from django.conf import settings

# ─── Lazy Supabase Client Initialization ──────────────────────────────────────
# We use a lazy pattern so the module can be imported even if env vars are missing
# (e.g., during collectstatic or migrations).

_supabase_client = None


def _get_client():
    """
    Returns a cached Supabase client instance.
    Raises RuntimeError if SUPABASE_URL or SUPABASE_SERVICE_KEY are not set.
    """
    global _supabase_client
    if _supabase_client is None:
        from supabase import create_client, Client

        url = getattr(settings, 'SUPABASE_URL', None)
        key = getattr(settings, 'SUPABASE_SERVICE_KEY', None)

        if not url or not key:
            raise RuntimeError(
                "SUPABASE_URL and SUPABASE_SERVICE_KEY must be set in .env "
                "for file storage to work."
            )

        _supabase_client = create_client(url, key)
    return _supabase_client


# ─── Bucket Names ─────────────────────────────────────────────────────────────
BUCKET_REPORTS = "reports"
BUCKET_DOCTOR_DOCS = "doctor-docs"


# ─── Upload Helper ────────────────────────────────────────────────────────────

def upload_file(file_obj, bucket: str, folder: str = "") -> str:
    """
    Upload a file to Supabase Storage and return the public/signed URL.

    Args:
        file_obj: Django InMemoryUploadedFile or TemporaryUploadedFile
        bucket:   Target bucket name ("reports" or "doctor-docs")
        folder:   Optional sub-folder path inside the bucket (e.g. "photos")

    Returns:
        str: The full URL of the uploaded file

    Raises:
        Exception: If upload fails
    """
    client = _get_client()

    # Generate a unique filename using UUID to avoid collisions
    original_name = file_obj.name
    ext = os.path.splitext(original_name)[1].lower()  # e.g. ".pdf", ".jpg"
    unique_name = f"{uuid.uuid4().hex}{ext}"

    # Build the storage path: folder/unique_name or just unique_name
    if folder:
        storage_path = f"{folder}/{unique_name}"
    else:
        storage_path = unique_name

    # Read the file content
    file_bytes = file_obj.read()

    # Determine content type
    content_type = getattr(file_obj, 'content_type', 'application/octet-stream')

    # Upload to Supabase Storage
    response = client.storage.from_(bucket).upload(
        path=storage_path,
        file=file_bytes,
        file_options={
            "content-type": content_type,
            "upsert": "true",  # overwrite if exists (unlikely with UUID)
        }
    )

    # Generate a signed URL (valid for 1 year = 31536000 seconds)
    # This keeps the bucket private while allowing access via signed URLs
    signed_url = get_signed_url(bucket, storage_path)

    return signed_url


def get_signed_url(bucket: str, path: str, expires_in: int = 31536000) -> str:
    """
    Generate a signed URL for a private file in Supabase Storage.

    Args:
        bucket:     Bucket name
        path:       File path inside the bucket
        expires_in: URL expiry in seconds (default: 1 year)

    Returns:
        str: Signed URL
    """
    client = _get_client()
    result = client.storage.from_(bucket).create_signed_url(path, expires_in)

    if isinstance(result, dict) and 'signedURL' in result:
        return result['signedURL']
    elif hasattr(result, 'signed_url'):
        return result.signed_url
    elif isinstance(result, dict) and 'error' in result:
        raise Exception(f"Signed URL error: {result['error']}")
    else:
        # Fallback: construct public URL
        supabase_url = getattr(settings, 'SUPABASE_URL', '')
        return f"{supabase_url}/storage/v1/object/public/{bucket}/{path}"


def get_public_url(bucket: str, path: str) -> str:
    """
    Get a public URL for a file (only works if bucket is public).

    Args:
        bucket: Bucket name
        path:   File path inside the bucket

    Returns:
        str: Public URL
    """
    client = _get_client()
    result = client.storage.from_(bucket).get_public_url(path)
    return result


def delete_file(bucket: str, paths: list) -> bool:
    """
    Delete file(s) from a Supabase Storage bucket.

    Args:
        bucket: Bucket name
        paths:  List of file paths to delete

    Returns:
        bool: True if deletion succeeded
    """
    try:
        client = _get_client()
        client.storage.from_(bucket).remove(paths)
        return True
    except Exception as e:
        print(f"[Supabase] Delete error: {e}")
        return False


# ─── Convenience Wrappers ─────────────────────────────────────────────────────

def upload_doctor_photo(file_obj) -> str:
    """Upload a doctor's profile photo to the doctor-docs bucket."""
    return upload_file(file_obj, BUCKET_DOCTOR_DOCS, folder="photos")


def upload_doctor_certificate(file_obj) -> str:
    """Upload a doctor's certificate to the doctor-docs bucket."""
    return upload_file(file_obj, BUCKET_DOCTOR_DOCS, folder="certificates")


def upload_doctor_noc(file_obj) -> str:
    """Upload a doctor's NOC document to the doctor-docs bucket."""
    return upload_file(file_obj, BUCKET_DOCTOR_DOCS, folder="noc")


def upload_patient_report(file_obj) -> str:
    """Upload a patient medical report to the reports bucket."""
    return upload_file(file_obj, BUCKET_REPORTS, folder="patient-reports")
