"""Idempotent synthetic demo workspace bootstrap (labelled DEMO DATA)."""

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from sentra_api.api.deps import SentraServices
from sentra_api.contracts.atlas import PermissionMatrix, SourceManifest
from sentra_api.contracts.phase5 import CreateResearchRunRequest
from sentra_api.contracts.phase6 import PriceObservationInput, PriceSeriesImportRequest


@dataclass(frozen=True, slots=True)
class DemoSeedSummary:
    report_id: str
    amendment_document_version_id: str
    price_observations_count: int


def _locate_synthetic_twin_dir() -> Path:
    candidates = (
        Path(__file__).resolve().parents[2] / "fixtures" / "synthetic_twin",
        Path.cwd() / "fixtures" / "synthetic_twin",
        Path.cwd() / "apps" / "api" / "fixtures" / "synthetic_twin",
    )
    for candidate in candidates:
        if (candidate / "manifest.json").is_file() and (candidate / "filing.html").is_file():
            return candidate
    raise FileNotFoundError("Could not locate fixtures/synthetic_twin directory")


def _synthetic_price_observations() -> list[PriceObservationInput]:
    observations: list[PriceObservationInput] = []
    cursor = date(2026, 5, 21)
    dates: list[date] = []
    while len(dates) < 68:
        if cursor.weekday() < 5:
            dates.append(cursor)
        cursor -= timedelta(days=1)
    dates.reverse()

    price = 940.0
    for idx, trade_date in enumerate(dates):
        wave = math.sin(idx * 0.45) * 8.5 + (-6.0 if idx % 5 == 0 else 2.8)
        price = max(700.0, round(price + wave, 2))
        dec = Decimal(f"{price:.2f}")
        observations.append(
            PriceObservationInput(
                trade_date=trade_date,
                close_price=dec,
                adjusted_close=dec,
            )
        )
    return observations


def seed_demo_workspace(
    services: SentraServices,
    *,
    include_prices: bool = False,
) -> DemoSeedSummary:
    """Populate synthetic v1 filing, published Council report, v2 amendment, and optional prices."""
    folder = _locate_synthetic_twin_dir()
    manifest = SourceManifest.model_validate_json((folder / "manifest.json").read_bytes())
    html = (folder / "filing.html").read_text()
    services.atlas.import_bytes(
        manifest=manifest,
        raw_bytes=html.encode(),
        media_type="text/html",
    )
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

    prices_count = 0
    if include_prices:
        _, prices_count = services.phase6_repo.save_price_series(
            PriceSeriesImportRequest(
                company_id=manifest.issuer.company_id,
                currency="INR",
                provider="Project-authored synthetic fixture",
                usage_basis="DEMO DATA offline forecast and risk verification",
                attribution="Sentra synthetic price fixture",
                is_synthetic=True,
                published_at=datetime(2026, 5, 21, 16, 0, tzinfo=ZoneInfo("Asia/Kolkata")),
                observed_at=datetime(2026, 5, 21, 16, 5, tzinfo=ZoneInfo("Asia/Kolkata")),
                permissions=PermissionMatrix(
                    retrieval="allowed",
                    retention="allowed",
                    excerpt_display="allowed",
                    model_processing="allowed",
                    public_export="allowed",
                ),
                observations=_synthetic_price_observations(),
            )
        )

    return DemoSeedSummary(
        report_id=run.report.report_id,
        amendment_document_version_id=filing.document_version.document_version_id,
        price_observations_count=prices_count,
    )
