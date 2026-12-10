"""SQLite persistence for dated price observations."""

import hashlib
from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import Decimal

from sentra_api.contracts.atlas import CutoffMode
from sentra_api.contracts.phase6 import PriceObservation, PriceSeriesImportRequest
from sentra_api.storage.sqlite import SentraRepository

_IST = timezone(timedelta(hours=5, minutes=30))


class Phase6Repository:
    """Typed repository for dated price series used by Quant, Forecast, and Risk."""

    def __init__(self, base_repo: SentraRepository) -> None:
        self._repo = base_repo

    def save_price_series(self, req: PriceSeriesImportRequest) -> tuple[int, int]:
        if req.permissions.retrieval != "allowed" or req.permissions.retention != "allowed":
            raise PermissionError("Price import requires retrieval and retention permissions")

        now = datetime.now(UTC)
        inserted = 0
        provider_hash = hashlib.sha256(req.provider.encode("utf-8")).hexdigest()[:8]
        with self._repo.connect() as conn:
            for item in req.observations:
                adj = item.adjusted_close if item.adjusted_close is not None else item.close_price
                pub_dt = req.published_at or datetime.combine(
                    item.trade_date, time(16, 0, 0), tzinfo=_IST
                )
                obs_dt = req.observed_at or now
                obs_id = f"px-{req.company_id}-{provider_hash}-{item.trade_date.isoformat()}"
                cur = conn.execute(
                    """
                    INSERT INTO price_observations (
                        observation_id, company_id, trade_date, close_price_decimal,
                        adjusted_close_decimal, currency, provider, usage_basis,
                        attribution, is_synthetic, published_at, published_at_utc,
                        observed_at, observed_at_utc, permissions_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(company_id, trade_date, provider) DO UPDATE SET
                        close_price_decimal = excluded.close_price_decimal,
                        adjusted_close_decimal = excluded.adjusted_close_decimal,
                        published_at = excluded.published_at,
                        published_at_utc = excluded.published_at_utc,
                        observed_at = excluded.observed_at,
                        observed_at_utc = excluded.observed_at_utc
                    """,
                    (
                        obs_id,
                        req.company_id,
                        item.trade_date.isoformat(),
                        str(item.close_price),
                        str(adj),
                        req.currency,
                        req.provider,
                        req.usage_basis,
                        req.attribution,
                        1 if req.is_synthetic else 0,
                        pub_dt.isoformat(),
                        pub_dt.astimezone(UTC).isoformat(),
                        obs_dt.isoformat(),
                        obs_dt.astimezone(UTC).isoformat(),
                        req.permissions.model_dump_json(),
                        now.isoformat(),
                    ),
                )
                inserted += cur.rowcount

            total = int(
                conn.execute(
                    "SELECT COUNT(*) FROM price_observations WHERE company_id = ?",
                    (req.company_id,),
                ).fetchone()[0]
            )
        return inserted, total

    def list_prices(
        self,
        *,
        company_id: str,
        cutoff: datetime | None = None,
        cutoff_mode: CutoffMode = "replay",
    ) -> list[PriceObservation]:
        with self._repo.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM price_observations
                WHERE company_id = ?
                ORDER BY trade_date ASC
                """,
                (company_id,),
            ).fetchall()

        cutoff_utc = cutoff.astimezone(UTC) if cutoff else None
        out: list[PriceObservation] = []
        for r in rows:
            pub_dt = datetime.fromisoformat(r["published_at"])
            obs_dt = datetime.fromisoformat(r["observed_at"])
            if cutoff_utc is not None:
                if pub_dt.astimezone(UTC) > cutoff_utc:
                    continue
                if cutoff_mode == "replay" and obs_dt.astimezone(UTC) > cutoff_utc:
                    continue
            out.append(
                PriceObservation(
                    observation_id=r["observation_id"],
                    company_id=r["company_id"],
                    trade_date=date.fromisoformat(r["trade_date"]),
                    close_price=Decimal(r["close_price_decimal"]),
                    adjusted_close=Decimal(r["adjusted_close_decimal"]),
                    currency=r["currency"],
                    provider=r["provider"],
                    usage_basis=r["usage_basis"],
                    attribution=r["attribution"],
                    is_synthetic=bool(r["is_synthetic"]),
                    published_at=pub_dt,
                    observed_at=obs_dt,
                )
            )
        return out
