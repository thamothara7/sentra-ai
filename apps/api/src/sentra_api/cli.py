"""CLI entry point for Atlas imports, source checks, and evidence inspection."""

import argparse
import json
import sys
from pathlib import Path

from sentra_api.api.deps import build_services
from sentra_api.atlas.parsers import MalformedDocumentError
from sentra_api.atlas.providers import ProviderUnavailableError
from sentra_api.atlas.sec_edgar import import_infosys_6k_from_sec
from sentra_api.atlas.service import UnauthorizedImportError
from sentra_api.config import SentraSettings
from sentra_api.contracts.api import EvidenceItem, EvidenceQueryResponse, SourceStatusResponse
from sentra_api.contracts.atlas import MediaType, SourceManifest
from sentra_api.contracts.temporal import parse_as_of_cutoff
from sentra_api.storage.sqlite import IdempotencyConflictError


def _infer_media_type(file_path: Path, explicit: str | None) -> MediaType:
    if explicit:
        return explicit  # type: ignore[return-value]
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        return "application/pdf"
    if suffix in {".html", ".htm"}:
        return "text/html"
    if suffix == ".json":
        return "application/json"
    return "text/plain"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sentra-atlas")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Override Sentra data directory (SQLite DB and raw blob store).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    imp = sub.add_parser("import-doc", help="Import an authorized local file with a manifest.")
    imp.add_argument("--manifest", type=Path, required=True, help="Path to manifest JSON.")
    imp.add_argument("--file", type=Path, required=True, help="Path to filing bytes.")
    imp.add_argument(
        "--media-type",
        choices=["text/html", "application/pdf", "application/json", "text/plain"],
        default=None,
    )
    imp.add_argument("--idempotency-key", default=None)

    fetch = sub.add_parser("fetch-doc", help="Fetch and import via restricted provider adapter.")
    fetch.add_argument("--manifest", type=Path, required=True, help="Path to manifest JSON.")
    fetch.add_argument("--provider-id", required=True)
    fetch.add_argument("--url", required=True)
    fetch.add_argument("--idempotency-key", default=None)

    sec = sub.add_parser(
        "import-sec-6k",
        help="Fetch and import a Form 6-K filing from SEC EDGAR (requires SENTRA_SEC_USER_AGENT).",
    )
    sec.add_argument("--cik", default="0001067491", help="SEC CIK (default: Infosys 0001067491).")
    sec.add_argument("--accession-number", default=None)
    sec.add_argument("--exhibit-name", default=None)
    sec.add_argument("--idempotency-key", default=None)

    sub.add_parser("sources-status", help="Show provider status and document counts.")

    ev = sub.add_parser("evidence", help="Query imported evidence with optional cutoff.")
    ev.add_argument("--company-id", default=None)
    ev.add_argument("--as-of", default=None)
    ev.add_argument("--metric-key", default=None)
    ev.add_argument("--include-unknown-publication-time", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = SentraSettings(data_dir=args.data_dir) if args.data_dir else SentraSettings()
    services = build_services(settings=settings)

    try:
        if args.command == "import-doc":
            manifest = SourceManifest.model_validate_json(args.manifest.read_text(encoding="utf-8"))
            raw_bytes = args.file.read_bytes()
            media_type = _infer_media_type(args.file, args.media_type)
            res = services.atlas.import_bytes(
                manifest=manifest,
                raw_bytes=raw_bytes,
                media_type=media_type,
                idempotency_key=args.idempotency_key,
            )
            print(res.model_dump_json(indent=2))
            return 0

        if args.command == "import-sec-6k":
            res = import_infosys_6k_from_sec(
                fetcher=services.fetcher,
                atlas=services.atlas,
                cik=args.cik,
                accession_number=args.accession_number,
                exhibit_name=args.exhibit_name,
                idempotency_key=args.idempotency_key,
            )
            print(res.model_dump_json(indent=2))
            return 0

        if args.command == "fetch-doc":
            manifest = SourceManifest.model_validate_json(args.manifest.read_text(encoding="utf-8"))
            raw_bytes, media_type = services.fetcher.fetch(
                provider_id=args.provider_id,
                provider_name=manifest.provider,
                url=args.url,
                terms_summary=manifest.usage_basis,
            )
            res = services.atlas.import_bytes(
                manifest=manifest,
                raw_bytes=raw_bytes,
                media_type=media_type,
                idempotency_key=args.idempotency_key,
            )
            print(res.model_dump_json(indent=2))
            return 0

        if args.command == "import-sec-6k":
            res = import_infosys_6k_from_sec(
                fetcher=services.fetcher,
                atlas=services.atlas,
                cik=args.cik,
                accession_number=args.accession_number,
                exhibit_name=args.exhibit_name,
                idempotency_key=args.idempotency_key,
            )
            print(res.model_dump_json(indent=2))
            return 0

        if args.command == "sources-status":
            providers, events, counts = services.repo.list_source_statuses()
            out = SourceStatusResponse(
                overall_status=(
                    "degraded"
                    if any(p.status in {"unavailable", "degraded"} for p in providers)
                    else "ok"
                ),
                documents_total=counts["total"],
                synthetic_documents_count=counts["synthetic"],
                genuine_documents_count=counts["genuine"],
                unknown_publication_time_count=counts["unknown_pub"],
                providers=providers,
                recent_import_events=events,
            )
            print(out.model_dump_json(indent=2))
            return 0

        if args.command == "evidence":
            cutoff = parse_as_of_cutoff(args.as_of)
            pairs, passages, excl_unk, excl_cut = services.repo.query_evidence(
                company_id=args.company_id,
                metric_key=args.metric_key,
                cutoff=cutoff,
                include_unknown_publication_time=args.include_unknown_publication_time,
            )
            ev_out = EvidenceQueryResponse(
                company_id=args.company_id,
                as_of=args.as_of,
                include_unknown_publication_time=args.include_unknown_publication_time,
                excluded_unknown_publication_count=excl_unk,
                excluded_cutoff_count=excl_cut,
                items=[
                    EvidenceItem(
                        fact=f,
                        document=d,
                        data_mode="DEMO DATA" if d.is_synthetic else "GENUINE FILING",
                    )
                    for f, d in pairs
                ],
                passages=passages,
            )
            print(ev_out.model_dump_json(indent=2))
            return 0
    except (
        MalformedDocumentError,
        UnauthorizedImportError,
        IdempotencyConflictError,
        ProviderUnavailableError,
        OSError,
        ValueError,
    ) as exc:
        print(json.dumps({"error": type(exc).__name__, "message": str(exc)}, indent=2), file=sys.stderr)
        return 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
