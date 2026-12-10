"""SEC EDGAR Form 6-K resolver and manifest builder using the restricted fetcher."""

import json
import re
from datetime import UTC, date, datetime
from typing import Any

from sentra_api.atlas.parsers import MalformedDocumentError
from sentra_api.atlas.providers import ProviderUnavailableError, RemoteSourceFetcher
from sentra_api.atlas.service import AtlasImportService
from sentra_api.contracts.atlas import (
    ImportResult,
    IssuerInput,
    PermissionMatrix,
    SourceManifest,
)

SEC_EDGAR_TERMS = (
    "SEC EDGAR Fair Access Policy (declared User-Agent, max 10 req/s, local cache). "
    "Public filing hosted by U.S. SEC; issuer-authored exhibits carry issuer attribution."
)


def _parse_sec_acceptance(raw: str | None) -> tuple[datetime | None, str]:
    if not raw:
        return None, "unknown"
    cleaned = raw.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        return None, "unknown"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt, "known"


def select_latest_6k_submission(
    submissions_payload: dict[str, Any],
    *,
    accession_number: str | None = None,
) -> dict[str, Any]:
    """Select the requested or latest Form 6-K entry from SEC submissions JSON."""
    recent = submissions_payload.get("filings", {}).get("recent", {})
    forms: list[str] = list(recent.get("form", []))
    accessions: list[str] = list(recent.get("accessionNumber", []))
    filing_dates: list[str] = list(recent.get("filingDate", []))
    acceptance_times: list[str] = list(recent.get("acceptanceDateTime", []))
    primary_docs: list[str] = list(recent.get("primaryDocument", []))
    descriptions: list[str] = list(recent.get("primaryDocDescription", []))

    for idx, form in enumerate(forms):
        if form != "6-K":
            continue
        acc = accessions[idx] if idx < len(accessions) else ""
        if accession_number and acc != accession_number:
            continue
        return {
            "accession_number": acc,
            "filing_date": filing_dates[idx] if idx < len(filing_dates) else None,
            "acceptance_datetime": acceptance_times[idx] if idx < len(acceptance_times) else None,
            "primary_document": primary_docs[idx] if idx < len(primary_docs) else None,
            "description": descriptions[idx] if idx < len(descriptions) else "Form 6-K",
        }

    raise ProviderUnavailableError(
        provider_id="sec-edgar",
        error_code="filing_not_found",
        message="No matching Form 6-K filing found in SEC EDGAR submissions",
        status_code=404,
    )


def _validate_cik(raw_cik: str) -> str:
    cleaned = raw_cik.strip()
    if not cleaned.isdigit() or len(cleaned) > 10 or int(cleaned) <= 0:
        raise MalformedDocumentError(f"Invalid SEC CIK {raw_cik!r}: must be 1 to 10 numeric digits")
    return cleaned.zfill(10)


def _validate_exhibit_name(raw_name: str) -> str:
    cleaned = raw_name.strip()
    if (
        not cleaned
        or "/" in cleaned
        or "\\" in cleaned
        or ".." in cleaned
        or "?" in cleaned
        or "#" in cleaned
        or not re.fullmatch(r"[A-Za-z0-9._-]+", cleaned)
    ):
        raise MalformedDocumentError(f"Invalid SEC exhibit filename {raw_name!r}")
    return cleaned


def import_infosys_6k_from_sec(
    *,
    fetcher: RemoteSourceFetcher,
    atlas: AtlasImportService,
    cik: str = "0001067491",
    accession_number: str | None = None,
    exhibit_name: str | None = None,
    idempotency_key: str | None = None,
) -> ImportResult:
    """Fetch an authorized Form 6-K filing from SEC EDGAR and import via Atlas."""
    padded_cik = _validate_cik(cik)
    validated_exhibit = _validate_exhibit_name(exhibit_name) if exhibit_name is not None else None
    sub_url = f"https://data.sec.gov/submissions/CIK{padded_cik}.json"
    sub_bytes, _ = fetcher.fetch(
        provider_id="sec-edgar",
        provider_name="SEC EDGAR Submissions & Archives",
        url=sub_url,
        terms_summary=SEC_EDGAR_TERMS,
    )
    try:
        submissions: dict[str, Any] = json.loads(sub_bytes.decode("utf-8"))
    except Exception as exc:
        raise MalformedDocumentError(f"Invalid SEC submissions JSON: {exc}") from exc

    selected = select_latest_6k_submission(submissions, accession_number=accession_number)
    acc_raw = str(selected["accession_number"])
    acc_no_hyphen = acc_raw.replace("-", "")
    if not re.fullmatch(r"[A-Za-z0-9-]+", acc_raw):
        raise MalformedDocumentError(f"Invalid SEC accession number {acc_raw!r}")
    cik_int = str(int(padded_cik))

    target_doc = validated_exhibit or _validate_exhibit_name(str(selected.get("primary_document") or ""))
    doc_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_no_hyphen}/{target_doc}"
    doc_bytes, media_type = fetcher.fetch(
        provider_id="sec-edgar",
        provider_name="SEC EDGAR Submissions & Archives",
        url=doc_url,
        terms_summary=SEC_EDGAR_TERMS,
    )

    published_dt, pub_status = _parse_sec_acceptance(selected.get("acceptance_datetime"))
    filing_date_str = selected.get("filing_date")
    try:
        period_end = date.fromisoformat(filing_date_str) if filing_date_str else None
    except ValueError as exc:
        raise MalformedDocumentError(f"Invalid SEC filingDate {filing_date_str!r}") from exc
    legal_name = str(submissions.get("name") or "Infosys Limited")
    tickers = submissions.get("tickers") or ["INFY"]
    exhibit_slug = (
        f"-{re.sub(r'[^a-z0-9]+', '-', validated_exhibit.lower()).strip('-')}"
        if validated_exhibit
        else ""
    )

    manifest = SourceManifest(
        document_id=f"sec-{padded_cik}-{acc_no_hyphen}{exhibit_slug}".lower(),
        title=f"{legal_name} Form 6-K ({selected.get('description') or target_doc})",
        filing_type="form_6k",
        issuer=IssuerInput(
            company_id="infosys-limited" if padded_cik == "0001067491" else f"sec-{padded_cik}",
            legal_name=legal_name,
            display_name="Infosys" if padded_cik == "0001067491" else legal_name,
            ticker=str(tickers[0]) if tickers else None,
            exchange="NSE/BSE/NYSE",
            cik=padded_cik,
        ),
        reporting_scope="Consolidated",
        accounting_standard="IFRS",
        period_label=filing_date_str or acc_raw,
        period_end=period_end,
        published_at=published_dt,
        publication_time_status="known" if pub_status == "known" else "unknown",
        source_url=doc_url,
        provider="SEC EDGAR",
        usage_basis=SEC_EDGAR_TERMS,
        attribution=f"{legal_name} Form 6-K (CIK {padded_cik}, accession {acc_raw}) via SEC EDGAR",
        is_synthetic=False,
        default_currency="INR",
        default_unit_scale="crore",
        default_display_unit="₹ crore",
        permissions=PermissionMatrix(
            retrieval="allowed",
            retention="allowed",
            excerpt_display="restricted",
            model_processing="unknown",
            public_export="denied",
            notes="SEC Fair Access retrieval allowed with declared User-Agent; issuer exhibit public redistribution denied.",
        ),
    )
    return atlas.import_bytes(
        manifest=manifest,
        raw_bytes=doc_bytes,
        media_type=media_type,
        idempotency_key=idempotency_key,
    )
