"""Authorized Atlas import endpoints (JSON, multipart upload, and provider fetch)."""

import base64
import binascii
from typing import Annotated

from fastapi import APIRouter, File, Form, Response, UploadFile, status
from pydantic import ValidationError

from sentra_api.api.deps import ServicesDep
from sentra_api.atlas.parsers import MalformedDocumentError
from sentra_api.atlas.sec_edgar import import_infosys_6k_from_sec
from sentra_api.contracts.api import JsonImportRequest, RemoteFetchImportRequest, Sec6KImportRequest
from sentra_api.contracts.atlas import ImportResult, MediaType, SourceManifest

router = APIRouter(prefix="/api/imports", tags=["imports"])


def _infer_upload_media_type(file: UploadFile, declared: MediaType | None) -> MediaType:
    if declared is not None:
        return declared
    ct = (file.content_type or "").split(";")[0].strip().lower()
    filename = (file.filename or "").lower()
    if ct == "application/pdf" or filename.endswith(".pdf"):
        return "application/pdf"
    if ct in {"text/html", "application/xhtml+xml"} or filename.endswith((".html", ".htm")):
        return "text/html"
    if ct == "application/json" or filename.endswith(".json"):
        return "application/json"
    return "text/plain"


@router.post("", response_model=ImportResult)
def import_document_json(
    payload: JsonImportRequest,
    response: Response,
    services: ServicesDep,
) -> ImportResult:
    if payload.content_utf8 is not None and payload.content_base64 is not None:
        raise MalformedDocumentError("Provide either content_utf8 or content_base64, not both")
    if payload.content_utf8 is None and payload.content_base64 is None:
        raise MalformedDocumentError("Provide either content_utf8 or content_base64")

    if payload.content_utf8 is not None:
        raw_bytes = payload.content_utf8.encode("utf-8")
    else:
        assert payload.content_base64 is not None
        try:
            raw_bytes = base64.b64decode(payload.content_base64, validate=True)
        except binascii.Error as exc:
            raise MalformedDocumentError("content_base64 is not valid base64") from exc

    result = services.atlas.import_bytes(
        manifest=payload.manifest,
        raw_bytes=raw_bytes,
        media_type=payload.media_type,
        idempotency_key=payload.idempotency_key,
    )
    response.status_code = status.HTTP_201_CREATED if result.created else status.HTTP_200_OK
    return result


@router.post("/multipart", response_model=ImportResult)
async def import_document_multipart(
    response: Response,
    manifest_json: Annotated[str, Form(...)],
    file: Annotated[UploadFile, File(...)],
    services: ServicesDep,
    media_type: Annotated[MediaType | None, Form()] = None,
    idempotency_key: Annotated[str | None, Form()] = None,
) -> ImportResult:
    try:
        manifest = SourceManifest.model_validate_json(manifest_json)
    except ValidationError as exc:
        raise MalformedDocumentError(f"Malformed source manifest: {exc.errors()[0]['msg']}") from exc

    raw_bytes = await file.read(services.settings.max_import_bytes + 1)
    if len(raw_bytes) > services.settings.max_import_bytes:
        raise MalformedDocumentError("Uploaded document exceeds maximum allowed size")

    resolved_media_type = _infer_upload_media_type(file, media_type)
    result = services.atlas.import_bytes(
        manifest=manifest,
        raw_bytes=raw_bytes,
        media_type=resolved_media_type,
        idempotency_key=idempotency_key,
    )
    response.status_code = status.HTTP_201_CREATED if result.created else status.HTTP_200_OK
    return result


@router.post("/fetch", response_model=ImportResult)
def import_document_from_provider(
    payload: RemoteFetchImportRequest,
    response: Response,
    services: ServicesDep,
) -> ImportResult:
    raw_bytes, media_type = services.fetcher.fetch(
        provider_id=payload.provider_id,
        provider_name=payload.manifest.provider,
        url=payload.url,
        terms_summary=payload.manifest.usage_basis,
    )
    result = services.atlas.import_bytes(
        manifest=payload.manifest,
        raw_bytes=raw_bytes,
        media_type=media_type,
        idempotency_key=payload.idempotency_key,
    )
    response.status_code = status.HTTP_201_CREATED if result.created else status.HTTP_200_OK
    return result


@router.post("/sec-6k", response_model=ImportResult)
def import_sec_6k_filing(
    payload: Sec6KImportRequest,
    response: Response,
    services: ServicesDep,
) -> ImportResult:
    result = import_infosys_6k_from_sec(
        fetcher=services.fetcher,
        atlas=services.atlas,
        cik=payload.cik,
        accession_number=payload.accession_number,
        exhibit_name=payload.exhibit_name,
        idempotency_key=payload.idempotency_key,
    )
    response.status_code = status.HTTP_201_CREATED if result.created else status.HTTP_200_OK
    return result
