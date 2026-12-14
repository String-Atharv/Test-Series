from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

import aioboto3
from botocore.exceptions import ClientError

from app.core.config import setting
from app.core.exceptions import ResourcenNotFoundError as ResourceNotFoundError


class StorageService:
    """Async S3/MinIO object storage service with controlled key builders."""

    def __init__(
        self,
        endpoint: str = setting.MINIO_ENDPOINT,
        external_endpoint: str = setting.MINIO_EXTERNAL_ENDPOINT,
        access_key: str = setting.MINIO_ACCESS_KEY,
        secret_key: str = setting.MINIO_SECRET_KEY,
        bucket: str = setting.MINIO_BUCKET,
        use_ssl: bool = setting.MINIO_SECURE,
    ) -> None:
        self._endpoint = endpoint
        self._external_endpoint = external_endpoint
        self._access_key = access_key
        self._secret_key = secret_key
        self._bucket = bucket
        self._use_ssl = use_ssl
        self._session = aioboto3.Session()

    @staticmethod
    def question_paper_key(test_id: UUID | str) -> str:
        """Build controlled storage key for a test's generated question paper."""
        return f"question-papers/{test_id}/paper.pdf"

    @staticmethod
    def checked_answer_key(evaluation_id: UUID | str) -> str:
        """Build controlled storage key for an evaluation's checked answer sheet."""
        return f"evaluations/{evaluation_id}/checked-answer.pdf"

    @asynccontextmanager
    async def _client(self, endpoint_url: str | None = None):
        async with self._session.client(
            "s3",
            endpoint_url=endpoint_url or self._endpoint,
            aws_access_key_id=self._access_key,
            aws_secret_access_key=self._secret_key,
            use_ssl=self._use_ssl,
        ) as client:
            yield client

    async def ensure_bucket_exists(self) -> None:
        """Create the configured bucket if it does not already exist."""
        async with self._client() as client:
            try:
                await client.head_bucket(Bucket=self._bucket)
            except ClientError as exc:
                code = exc.response.get("Error", {}).get("Code", "")
                if code in ("404", "NoSuchBucket"):
                    await client.create_bucket(Bucket=self._bucket)
                else:
                    raise

    async def upload_bytes(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/pdf",
    ) -> int:
        """Upload raw bytes to object storage and return byte size."""
        await self.ensure_bucket_exists()
        async with self._client() as client:
            await client.put_object(
                Bucket=self._bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
            )
        return len(data)

    async def delete_object(self, key: str) -> None:
        """Delete an object by key."""
        async with self._client() as client:
            await client.delete_object(Bucket=self._bucket, Key=key)

    async def stream_object(
        self,
        key: str,
        chunk_size: int = 64 * 1024,
    ) -> AsyncIterator[bytes]:
        """Stream an object's bytes in chunks; raises ResourceNotFoundError if missing."""
        async with self._client() as client:
            try:
                response = await client.get_object(Bucket=self._bucket, Key=key)
            except ClientError as exc:
                code = exc.response.get("Error", {}).get("Code", "")
                if code in ("404", "NoSuchKey"):
                    raise ResourceNotFoundError(f"Stored file not found: {key}") from exc
                raise

            body = response["Body"]
            async for chunk in body.iter_chunks(chunk_size=chunk_size):
                yield chunk

    async def generate_presigned_url(self, key: str, expires_in: int = 300) -> str:
        """Generate a short-lived presigned GET URL using the external endpoint."""
        async with self._client(endpoint_url=self._external_endpoint) as client:
            return await client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": key},
                ExpiresIn=expires_in,
            )


storage_service = StorageService()
