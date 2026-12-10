"""Atlas ingestion service enforcing manifest rights, hashes, extraction, and deduplication."""

import hashlib
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sentra_api.atlas.parsers import MalformedDocumentError, extract_document_contents
from sentra_api.config import SentraSettings
from sentra_api.contracts.atlas import ImportResult, MediaType, SourceManifest
from sentra_api.storage.blob_store import BlobStore
from sentra_api.storage.sqlite import IdempotencyConflictError, SentraRepository

if TYPE_CHECKING:
    from sentra_api.shield.service import ShieldService


class UnauthorizedImportError(Exception):
    """Raised when manifest permissions do not authorize retrieval and retention."""


class AtlasImportService:
    """Owns authorized document ingestion, hashing, extraction, and version persistence."""

    def __init__(
        self,
        *,
        settings: SentraSettings,
        repo: SentraRepository,
        blobs: BlobStore,
        shield: "ShieldService | None" = None,
    ) -> None:
        self._settings = settings
        self._repo = repo
        self._blobs = blobs
        self._shield = shield

    def import_bytes(
        self,
        *,
        manifest: SourceManifest,
        raw_bytes: bytes,
        media_type: MediaType,
        idempotency_key: str | None = None,
    ) -> ImportResult:
        request_fingerprint = self._compute_request_fingerprint(manifest, raw_bytes, media_type)

        if idempotency_key:
            existing_evt = self._repo.get_idempotent_event(idempotency_key)
            if existing_evt is not None and existing_evt["request_fingerprint"] != request_fingerprint:
                raise IdempotencyConflictError(
                    "Idempotency key already used with a different manifest or payload"
                )

        if not raw_bytes:
            self._repo.record_import_event(
                outcome="rejected_malformed",
                detail="Document bytes are empty",
                request_fingerprint=request_fingerprint,
                company_id=manifest.issuer.company_id,
                provider=manifest.provider,
                source_url=manifest.source_url,
            )
            raise MalformedDocumentError("Document bytes are empty")

        if len(raw_bytes) > self._settings.max_import_bytes:
            self._repo.record_import_event(
                outcome="rejected_malformed",
                detail=f"Document size {len(raw_bytes)} exceeds limit {self._settings.max_import_bytes}",
                request_fingerprint=request_fingerprint,
                company_id=manifest.issuer.company_id,
                provider=manifest.provider,
                source_url=manifest.source_url,
            )
            raise MalformedDocumentError("Document exceeds maximum allowed upload size")

        if (
            manifest.permissions.retrieval != "allowed"
            or manifest.permissions.retention != "allowed"
        ):
            self._repo.record_import_event(
                outcome="rejected_unauthorized",
                detail="Manifest permissions must allow both retrieval and retention",
                request_fingerprint=request_fingerprint,
                company_id=manifest.issuer.company_id,
                provider=manifest.provider,
                source_url=manifest.source_url,
            )
            raise UnauthorizedImportError(
                "Import rejected: manifest permissions must explicitly allow retrieval and retention"
            )

        content_sha256 = self._blobs.compute_sha256(raw_bytes)
        if manifest.expected_sha256 and manifest.expected_sha256 != content_sha256:
            self._repo.record_import_event(
                outcome="rejected_malformed",
                detail="SHA-256 digest mismatch against manifest expected_sha256",
                request_fingerprint=request_fingerprint,
                company_id=manifest.issuer.company_id,
                provider=manifest.provider,
                source_url=manifest.source_url,
                content_sha256=content_sha256,
            )
            raise MalformedDocumentError(
                "Computed SHA-256 does not match manifest expected_sha256"
            )

        try:
            facts, passages = extract_document_contents(raw_bytes, media_type, manifest)
        except MalformedDocumentError as exc:
            self._repo.record_import_event(
                outcome="rejected_malformed",
                detail=str(exc),
                request_fingerprint=request_fingerprint,
                company_id=manifest.issuer.company_id,
                provider=manifest.provider,
                source_url=manifest.source_url,
                content_sha256=content_sha256,
            )
            raise

        blob_relpath = self._blobs.write_bytes(raw_bytes, content_sha256)
        observed_at = manifest.observed_at or datetime.now(UTC)

        with self._repo.write_transaction():
            doc_version, created = self._repo.save_document_bundle(
                manifest=manifest,
                content_sha256=content_sha256,
                byte_size=len(raw_bytes),
                media_type=media_type,
                blob_relpath=blob_relpath,
                observed_at=observed_at,
                facts=facts,
                passages=passages,
                idempotency_key=idempotency_key,
                request_fingerprint=request_fingerprint,
            )

            stored_facts = self._repo.list_facts_for_document(doc_version.document_version_id)
            stored_passages = self._repo.list_passages_for_document(doc_version.document_version_id)
            if created and self._shield is not None:
                self._shield.evaluate_document(doc_version.document_version_id)
            provider_id = "synthetic-fixture" if manifest.is_synthetic else "local-manifest"
            self._repo.upsert_provider_status(
                provider_id=provider_id,
                provider_name=(
                    "Project-Authored Synthetic Twin"
                    if manifest.is_synthetic
                    else "Authorized Local Manifest Import"
                ),
                provider_kind="document_source",
                status="healthy",
                terms_summary=manifest.usage_basis,
                success=True,
            )

        hand_checked_count = sum(1 for f in stored_facts if f.is_hand_checked)
        return ImportResult(
            status="imported" if created else "duplicate",
            created=created,
            document_version=doc_version,
            facts_count=len(stored_facts),
            passages_count=len(stored_passages),
            hand_checked_facts_count=hand_checked_count,
            facts=stored_facts,
            message=(
                f"Imported document version {doc_version.document_version_id}"
                if created
                else f"Duplicate document matched existing version {doc_version.document_version_id}"
            ),
        )

    @staticmethod
    def _compute_request_fingerprint(
        manifest: SourceManifest,
        raw_bytes: bytes,
        media_type: MediaType,
    ) -> str:
        hasher = hashlib.sha256()
        hasher.update(manifest.model_dump_json().encode("utf-8"))
        hasher.update(media_type.encode("utf-8"))
        hasher.update(raw_bytes)
        return hasher.hexdigest()
