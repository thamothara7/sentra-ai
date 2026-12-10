"""Prepare synthetic filing versions and one parent report for an offline ShockLab demo."""

from pathlib import Path

from sentra_api.api.deps import build_services
from sentra_api.contracts.atlas import SourceManifest
from sentra_api.contracts.phase5 import CreateResearchRunRequest


def main() -> None:
    services = build_services()
    folder = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic_twin"
    manifest = SourceManifest.model_validate_json((folder / "manifest.json").read_bytes())
    html = (folder / "filing.html").read_text()
    services.atlas.import_bytes(manifest=manifest, raw_bytes=html.encode(), media_type="text/html")
    run = services.council.start_run(
        CreateResearchRunRequest(
            company_id=manifest.issuer.company_id,
            as_of="2026-05-21",
            provider_mode="fixture_only",
            idempotency_key="shocklab-demo-parent-v1",
        )
    )
    if run.report is None:
        raise RuntimeError(f"Could not prepare the demo report: {run.run.status}")
    corrected = manifest.model_dump(mode="json")
    corrected.update(
        title="Amended FY26 results (DEMO DATA)",
        published_at="2026-06-05T16:00:00+05:30",
        observed_at="2026-06-06T09:00:00+05:30",
    )
    corrected["hand_checked_expectations"][1]["expected_value_decimal"] = "1150"
    filing = services.atlas.import_bytes(
        manifest=SourceManifest.model_validate(corrected),
        raw_bytes=html.replace("1,200", "1,150").encode(),
        media_type="text/html",
    )
    print("DEMO DATA", run.report.report_id, filing.document_version.document_version_id)


if __name__ == "__main__":
    main()
