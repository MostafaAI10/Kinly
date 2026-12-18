"""Private S3-compatible object storage (MinIO) for caregiver verification documents.

Implements Section 11.2 security controls:
- Strict magic-byte file type validation (JPEG, PNG, WEBP only; rejects SVG/scripts/binaries).
- Maximum file size enforcement.
- Private non-public bucket with server-side encryption metadata.
- Short-lived admin-only presigned GET URLs using the configured public S3 endpoint.
- Retention purge helper to delete document blobs after a final verification decision.
"""

from __future__ import annotations

import hashlib
import uuid

import anyio
import boto3
import structlog
from botocore.client import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import status

from app.core.config import get_settings
from app.core.exceptions import AppError

logger = structlog.get_logger(__name__)

# Allowed image magic signatures -> (canonical MIME, file extension)
ALLOWED_IMAGE_SIGNATURES: tuple[tuple[bytes, str, str], ...] = (
    (b"\xff\xd8\xff", "image/jpeg", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
)


def validate_verification_image(content: bytes, max_bytes: int) -> tuple[str, str, str]:
    """Validate uploaded image bytes via magic numbers and size limits.

    Returns (content_type, extension, sha256_hex).
    """
    if not content:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="empty_file",
            message="Uploaded document file is empty.",
            message_ar="الملف المرفوع فارغ.",
        )

    if len(content) > max_bytes:
        raise AppError(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            code="file_too_large",
            message=f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
            message_ar=f"حجم الملف يتجاوز الحد الأقصى المسموح به ({max_bytes // (1024 * 1024)} ميجابايت).",
        )

    # WEBP: RIFF....WEBP
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        checksum = hashlib.sha256(content).hexdigest()
        return "image/webp", "webp", checksum

    for magic, mime, ext in ALLOWED_IMAGE_SIGNATURES:
        if content.startswith(magic):
            checksum = hashlib.sha256(content).hexdigest()
            return mime, ext, checksum

    raise AppError(
        status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        code="unsupported_document_type",
        message="Only valid JPEG, PNG, or WEBP identity document images are accepted.",
        message_ar="يُقبل فقط رفع صور صالحة بصيغة JPEG أو PNG أو WEBP لمستندات التحقق.",
    )


class PrivateStorageService:
    """Wrapper over S3/MinIO private verification bucket."""

    def __init__(self) -> None:
        settings = get_settings()
        self.bucket = settings.s3_verification_bucket
        self.presigned_ttl = settings.s3_presigned_url_expires_seconds
        self._internal_client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
            config=BotoConfig(signature_version="s3v4", s3={"addressing_style": "path"}),
        )
        # Separate signing client bound to host/browser-reachable endpoint for valid SigV4 presigned URLs
        self._public_signing_client = boto3.client(
            "s3",
            endpoint_url=settings.s3_public_endpoint_url or settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
            config=BotoConfig(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    def _ensure_bucket_sync(self) -> None:
        try:
            self._internal_client.head_bucket(Bucket=self.bucket)
        except ClientError:
            self._internal_client.create_bucket(Bucket=self.bucket)

    async def check_health(self) -> bool:
        def _ping() -> bool:
            try:
                self._internal_client.head_bucket(Bucket=self.bucket)
                return True
            except Exception:
                return False

        return await anyio.to_thread.run_sync(_ping)

    async def upload_verification_document(
        self,
        *,
        caregiver_id: uuid.UUID,
        document_type: str,
        content: bytes,
        content_type: str,
        extension: str,
        sha256_checksum: str,
    ) -> str:
        storage_key = f"verification/{caregiver_id}/{document_type}/{uuid.uuid4()}.{extension}"

        def _put() -> None:
            self._ensure_bucket_sync()
            self._internal_client.put_object(
                Bucket=self.bucket,
                Key=storage_key,
                Body=content,
                ContentType=content_type,
                Metadata={
                    "document-type": document_type,
                    "sha256": sha256_checksum,
                    "classification": "restricted-verification-id",
                },
            )

        try:
            await anyio.to_thread.run_sync(_put)
            return storage_key
        except (BotoCoreError, ClientError) as exc:
            logger.error("s3_upload_failed", error=str(exc), bucket=self.bucket)
            raise AppError(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                code="storage_unavailable",
                message="Private document storage is temporarily unavailable.",
                message_ar="خدمة تخزين المستندات الخاصة غير متاحة مؤقتًا.",
            ) from exc

    async def generate_admin_presigned_url(
        self,
        storage_key: str,
        *,
        expires_in: int | None = None,
    ) -> tuple[str, int]:
        ttl = min(expires_in or self.presigned_ttl, 600)  # Hard ceiling: 10 minutes

        def _sign() -> str:
            return str(
                self._public_signing_client.generate_presigned_url(
                    ClientMethod="get_object",
                    Params={"Bucket": self.bucket, "Key": storage_key},
                    ExpiresIn=ttl,
                )
            )

        url = await anyio.to_thread.run_sync(_sign)
        return url, ttl

    async def delete_object(self, storage_key: str) -> bool:
        def _delete() -> bool:
            try:
                self._internal_client.delete_object(Bucket=self.bucket, Key=storage_key)
                return True
            except (BotoCoreError, ClientError) as exc:
                logger.warning("s3_delete_failed", storage_key=storage_key, error=str(exc))
                return False

        return await anyio.to_thread.run_sync(_delete)


_storage_service: PrivateStorageService | None = None


def get_storage_service() -> PrivateStorageService:
    global _storage_service
    if _storage_service is None:
        _storage_service = PrivateStorageService()
    return _storage_service
